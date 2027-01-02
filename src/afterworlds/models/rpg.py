"""RPG adjudication DTOs and visible-state payload — CRD Issue 15.

These models are the typed boundaries between the RPG Adjudication Loop,
the d20 Rules System Adapter, the Writer pass, and the Sojourner-facing
visible-state surface.

Architectural invariants enforced here:
- ``RollProposal`` carries no result, no DC, no numeric modifier field.
  Roll-authorship enforcement is structural: the schema makes it physically
  impossible for a model to embed a trust-relevant number in a proposal.
- ``ResolvedAdjudicationRecord`` is immutable (frozen=True) and carries the
  full mechanical audit payload.  It is INTERNAL — never exposed directly to
  the Writer or the Sojourner.
- ``WriterAdjudicationView`` is the visibility-filtered Writer-facing record.
  For HIDDEN rolls, ``total``, ``dc``, and ``outcome`` are None.
- Hidden modifiers and their existence, an instruction's backend-only fields
  and a decision's effects never appear in a player-facing view (CRD Issue
  15b, 15b-17).
- ``RpgVisibleState`` is character-visible only; hidden state excluded by
  construction.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Literal, Self
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    field_validator,
    model_validator,
)

from afterworlds.models.enums import (
    ActionResolutionStatus,
    ConditionVisibility,
    DiceSelectionRule,
    ModifierVisibility,
    ResolvedStepKind,
    RollAdjustmentTiming,
    RollContribution,
    RollPurpose,
    RollSubmissionSource,
    RollVisibility,
    RpgInteractionPhase,
    SequenceInteractionKind,
)

# ---------------------------------------------------------------------------
# Roll proposal DTOs (model-emitted; no trust-relevant numbers)
# ---------------------------------------------------------------------------


class SubjectRef(BaseModel):
    """A character or continuing creature of the story, by id (CRD Issue 15c).
    Code checks that it belongs to the story before reading it."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Literal["character", "creature"]
    subject_id: UUID


#: Where an attack's target is relative to the attacker, as the GameMaster
#: selects it from the options code generates for this attack (Owner decision
#: OD-15c-1): within the weapon's reach (melee), within its normal range,
#: beyond normal but within long range, or beyond long range.
RangeBand = Literal[
    "within_reach",
    "within_normal_range",
    "beyond_normal_within_long_range",
    "beyond_long_range",
]
#: The degree of cover the target has against this attack (``play.combat``).
CoverDegree = Literal["none", "half", "three_quarters", "total"]
#: The light and obscurement at a subject's location, as it bears on seeing
#: it (``rules-glossary.md`` Vision and Light). Code derives sight from these,
#: the subjects' recorded conditions and source-qualified senses; it executes
#: bright and dim light only and refuses the rest until sense ranges are
#: supplied for the operation.
LightLevel = Literal[
    "bright", "dim", "darkness", "magical_darkness", "heavily_obscured"
]


class HeldItem(BaseModel):
    """One item in a subject's hands, and how many hands hold it."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    item_id: UUID
    hands: Literal[1, 2]


class HandFacts(BaseModel):
    """The GameMaster's hand/grip facts for the acting subject (Owner decision
    2026-10-12): the actual held items in its hands and the hands left free.
    Code validates them; they establish no ammunition, action or waiver."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    held: tuple[HeldItem, ...]
    free_hands: Literal[0, 1, 2]


class EnemyNear(BaseModel):
    """The GameMaster's fact (CRD Issue 15d, #231 M1) that *enemy*, a
    creature an operation can damage, is *character*'s enemy and within 10
    feet of it, for a rule that turns on another's drop of such a creature
    (Dark One's Blessing, ``classes.md``:9682). Code derives neither."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    character: SubjectRef
    enemy: SubjectRef


class AuraCoverage(BaseModel):
    """The GameMaster's identification (CRD Issue 15d, #231 M1) that
    *holder*'s save aura covers exactly *covers*, its allies in reach, for an
    area effect whose one ``auras_in_range`` list could not say which of
    several targets a holder covers. Code derives no allegiance or range."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    holder: SubjectRef
    covers: tuple[SubjectRef, ...] = Field(min_length=1)


class ReactionCoverage(BaseModel):
    """The GameMaster's spatial fact (CRD Issue 15d, #231 M1) that a
    creature holding a roll Reaction (a ``check_save_reaction`` holder:
    Burst of Ingenuity, "another creature within 30 feet") is within its
    range of exactly *rollers*, other targets of one area effect. Its own
    save needs no naming. Range only: never allegiance, a use or a
    decline. Distinct from :class:`AuraCoverage`, which is ally-only."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    holder: SubjectRef
    rollers: tuple[SubjectRef, ...] = Field(min_length=1)


class WeaponAttackSelection(BaseModel):
    """The GameMaster's selections for one ``weapon_attack``: identities and
    approved contextual facts only, never a number. Code validates each
    against the weapon, the subjects and the source, and derives every value.
    The facts are recorded with this attack's provenance; they are not a
    reusable position record."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    #: The weapon, or null for an Unarmed Strike (``unarmed_strike``).
    weapon_item_id: UUID | None
    target: SubjectRef
    range: RangeBand
    cover: CoverDegree
    attacker_light: LightLevel
    target_light: LightLevel
    #: For a ranged attack: the enemies the GameMaster identifies within 5
    #: feet of the attacker (an empty list: none). Code checks each can see
    #: the attacker and isn't Incapacitated (``play.combat/close_combat``).
    hostiles_within_5_feet: tuple[SubjectRef, ...] | None = None
    #: The story's save-affecting aura holders whose aura covers a creature
    #: this attack forces to save, or the target of a no-save Charmed or
    #: Frightened hit; and (#231 M1) the creatures whose Bound or Confer Fire
    #: Resistance covers the damaged creature (an empty list: none). The same
    #: contract holds on the creature routes' ``auras_in_range``.
    auras_in_range: tuple[SubjectRef, ...] | None = None
    #: Whether the attacker is within 5 feet of the target, for a rule that
    #: turns on it (Prone, and Paralyzed's or Unconscious's automatic
    #: Critical Hit). A melee attack with a 5-foot reach implies it.
    target_within_5_feet: bool | None = None
    #: A Versatile weapon used in two hands; a Thrown weapon thrown; a
    #: Finesse weapon's chosen ability.
    two_handed: bool = False
    thrown: bool = False
    ability: str | None = None
    #: What the attacker holds in its hands, and how (required).
    hands: HandFacts | None = None
    #: For a weapon with the Ammunition property: the held ammunition item
    #: fired (OD-15c-1 selection; code checks its typed kind, the weapons it
    #: serves and the quantity, and expends one whether the attack hits).
    ammunition_item_id: UUID | None = None
    #: A melee attack that would reduce the target to 0 Hit Points knocks it
    #: out instead (``knocking_out``, optional for the attacker).
    knock_out: bool = False
    #: Use the weapon's optional mastery property (Graze, Push, Slow, Topple),
    #: which the wielder's Weapon Mastery feature must cover. Sap and Vex are
    #: not optional and apply whenever it does.
    mastery: bool = False
    #: Push: how far the target is pushed straight away, up to the source's
    #: distance (OD-15c-1).
    push_ft: Literal[5, 10] | None = None
    #: Cleave's extra attack, against a second creature, made with the same
    #: weapon after the previous attack hit. ``cleave_within_5_feet`` is the
    #: GameMaster's fact that the second creature is within 5 feet of the
    #: first (OD-15c-1).
    cleave: bool = False
    #: The Light property's extra attack, after an Attack action attack with
    #: another Light weapon this turn: as a Bonus Action (``light``) or, with
    #: the weapon's Nick mastery, as part of the Attack action (``nick``).
    #: #231 M2: ``martial_arts``, Martial Arts' Unarmed Strike as a Bonus
    #: Action (no Attack action needed first); ``flurry_of_blows``, one of
    #: Flurry of Blows' Unarmed Strikes (its first takes the Bonus Action and
    #: the Focus Point). ``horde_breaker``: Hunter's Prey's Horde Breaker,
    #: once on the Ranger's turn, with the same weapon right after an attack,
    #: against another creature it hasn't attacked this turn within 5 feet of
    #: that attack's target (``horde_breaker_within_5_feet``, the
    #: GameMaster's fact).
    extra: (
        Literal["light", "nick", "martial_arts", "flurry_of_blows", "horde_breaker"]
        | None
    ) = None
    horde_breaker_within_5_feet: bool | None = None
    #: #231 M2: Stunning Strike if this Monk weapon or Unarmed Strike hits
    #: (its Focus Point is spent and the save rolled only on a hit).
    stunning_strike: bool = False
    #: #231 M2: Open Hand Technique's effect if this Flurry of Blows strike
    #: hits (a Push moves the target, so it is stated before the die).
    open_hand_technique: Literal["addle", "push", "topple"] | None = None
    #: #231 M2: Open Hand's Push distance, the Monk's choice ("up to"), in
    #: 5-foot steps up to the typed maximum; stated with ``push`` only.
    open_hand_push_ft: Literal[5, 10, 15] | None = None
    #: #231 M2 riders, each the attacker's choice stated with the attack:
    #: Reckless Attack on its first attack roll of its own turn; Steady Aim
    #: (its Bonus Action, for this attack, unmoved this turn); Cunning
    #: Strike's effect, paid from Sneak Attack's dice if it is dealt.
    reckless_attack: bool = False
    steady_aim: bool = False
    cunning_strike: Literal["poison", "trip", "withdraw"] | None = None
    #: #231 M2 party lane: Withdraw's half-Speed move after the attack, as
    #: waypoint squares on the scene's map (as ``CreatureMoveSelection.route``);
    #: the Rogue's choice, stated with ``withdraw`` only. Null without a map.
    withdraw_route: tuple[str, ...] | None = Field(default=None, min_length=1)
    #: #231 M2 Champion: Remarkable Athlete's move "immediately after you score
    #: a Critical Hit", up to half Speed without provoking Opportunity Attacks
    #: (:mod:`.pipeline.rpg.athlete`); offered only if this attack is one, the
    #: attacker's choice then. On a mapped scene its waypoint squares
    #: (``athlete_route``); off the map ``athlete_move`` true (where to is
    #: narrated; offered there when null too). False: declined in advance.
    athlete_route: tuple[str, ...] | None = Field(default=None, min_length=1)
    athlete_move: StrictBool | None = None
    #: #231 M2 Paladin: Sacred Weapon, expending a Channel Divinity use to
    #: imbue this held Melee weapon as the Attack action is taken.
    sacred_weapon: bool = False
    cleave_within_5_feet: bool | None = None
    #: Whether the GameMaster identifies the target as the attacker's enemy,
    #: for a rule that turns on it (an attack roll against an enemy extends
    #: Rage, CRD Issue 15d). Code derives no allegiance; null: not stated.
    target_is_enemy: bool | None = None
    #: CRD Issue 15d (#231 M1): each character (other than the attacker) to
    #: whom the target is an enemy within 10 feet (:class:`EnemyNear`; an
    #: empty list: none). Null: not stated.
    enemies_within_10_feet: tuple[EnemyNear, ...] | None = None
    #: CRD Issue 15d (#231): an Unarmed Strike instead of a weapon, with the
    #: effect option the attacker chose (``glossary.unarmed_strike``).
    unarmed_strike: (
        Literal["damage_option", "grapple_option", "shove_option"] | None
    ) = None
    #: #231 M2: a Grapple's or Shove's save, the target's own choice
    #: (rules-glossary.md:1499, 1501): stated by the GameMaster for a companion
    #: or a creature, never for the Sojourner's hero, who is asked. A Shove's
    #: outcome is the attacker's choice (its push is ``push_ft``).
    save_ability: Literal["strength", "dexterity"] | None = None
    shove_outcome: Literal["push", "prone"] | None = None
    #: #231 M2 Grappler's Punch and Grab (feats.md:77): on this Unarmed
    #: Strike's Damage hit, its Grapple too; the attacker's choice, stated with
    #: a ``damage_option`` (``save_ability`` then names the target's save).
    punch_and_grab: bool = False
    #: #231 M2 P1-02: the attacker's allies the GameMaster identifies within
    #: 5 feet of the target (an empty list: none), for Sneak Attack without
    #: Advantage. Code checks each is another read creature and not
    #: Incapacitated; the scene's map refuses a distance it contradicts.
    allies_within_5_feet_of_target: tuple[SubjectRef, ...] | None = None
    #: #231 M2 everyday: whether the target can see the attacker, stated for
    #: a hidden attacker (Invisible's "If a creature can somehow see you").
    #: Null: not stated.
    target_sees_attacker: StrictBool | None = None
    #: #231 M2 everyday: whether the attacker can see a hidden target.
    attacker_sees_target: StrictBool | None = None
    #: #231 M2 everyday vision: the distance between them, where a sense's
    #: range decides sight (the map refuses one it measures otherwise).
    distance_ft: int | None = Field(default=None, ge=0)
    #: Whether an unseen, unheard target is where the attack is aimed.
    target_at_aimed_location: StrictBool | None = None
    #: A Heavily Obscured space (fog) between them: each side's sight is
    #: then stated unless its Blindsight reaches.
    through_heavily_obscured: StrictBool | None = None
    #: Whether the target touches the surface the attacker does (not in the
    #: air), where the attacker's Tremorsense would pinpoint it.
    target_on_shared_surface: StrictBool | None = None

    @model_validator(mode="after")
    def _weapon_or_unarmed(self) -> Self:
        if (self.weapon_item_id is None) == (self.unarmed_strike is None):
            raise ValueError("an attack names a weapon or an Unarmed Strike, not both")
        saving = self.unarmed_strike in ("grapple_option", "shove_option")
        if self.punch_and_grab and self.unarmed_strike != "damage_option":
            raise ValueError("Punch and Grab rides an Unarmed Strike's Damage option")
        if self.save_ability is not None and not (saving or self.punch_and_grab):
            raise ValueError("only a Grapple or Shove names the target's save")
        if self.shove_outcome is not None and self.unarmed_strike != "shove_option":
            raise ValueError("only a Shove names an outcome")
        if self.athlete_move is not None and self.athlete_route is not None:
            raise ValueError(
                "Remarkable Athlete's move is athlete_route on a map, athlete_move "
                "off it (or false, declined), not both"
            )
        return self


class CreatureAttackSelection(BaseModel):
    """The GameMaster's selections for one ``creature_attack``: the attacking
    creature, one of its printed attack entries, the target, and the approved
    contextual facts (OD-15c-1). Never a number."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    attacker: SubjectRef
    entry: str = Field(min_length=1)
    target: SubjectRef
    range: RangeBand
    cover: CoverDegree
    attacker_light: LightLevel
    target_light: LightLevel
    hostiles_within_5_feet: tuple[SubjectRef, ...] | None = None
    target_within_5_feet: bool | None = None
    #: For a trait like Pack Tactics: the attacker's allies the GameMaster
    #: identifies within 5 feet of the target (an empty list: none).
    allies_within_5_feet_of_target: tuple[SubjectRef, ...] | None = None
    auras_in_range: tuple[SubjectRef, ...] | None = None
    #: Part of the attacker's Multiattack: consecutive ``creature_attack``
    #: proposals by one creature marked so form one Multiattack action, which
    #: must match one of its printed alternatives.
    multiattack: bool = False
    #: For an entry printing a charge (*"moved 20+ feet straight toward it
    #: immediately before the hit"*): whether the attacker did (OD-15c-1).
    moved_straight_toward_target: bool | None = None
    #: #231 M2 everyday: whether the attacker can see a hidden target
    #: (Invisible's "If a creature can somehow see you"). Null: not stated.
    attacker_sees_target: StrictBool | None = None
    #: #231 M2 everyday: whether the target can see a hidden attacker.
    target_sees_attacker: StrictBool | None = None
    #: #231 M2 everyday vision: as :class:`WeaponAttackSelection`'s.
    distance_ft: int | None = Field(default=None, ge=0)
    target_at_aimed_location: StrictBool | None = None
    through_heavily_obscured: StrictBool | None = None
    target_on_shared_surface: StrictBool | None = None
    #: The follow-up attack an entry's hit allows (*"can make one Bite
    #: attack against it"*): it directly follows that attack, against its
    #: target, and takes no action of its own.
    follows_up: bool = False
    #: CRD Issue 15d (#231 M1): each character to whom the target is an
    #: enemy within 10 feet (:class:`EnemyNear`; an empty list: none).
    enemies_within_10_feet: tuple[EnemyNear, ...] | None = None
    #: #231 M2, One Grapple per Hand (rules-glossary.md:840), for an entry
    #: that grapples: which of its grasping parts the attack uses (1-based),
    #: and, only where its stat block doesn't print how many it has, how
    #: many parts that grapple separately (the GameMaster's anatomy fact).
    grasp_part: int | None = Field(default=None, ge=1)
    grasp_parts: int | None = Field(default=None, ge=1)


class CreatureSaveEffectSelection(BaseModel):
    """The GameMaster's selections for one ``creature_save_effect``: the source
    creature, one of its printed save-effect entries, and the creatures in
    its area or otherwise subject to it (OD-15c-1). Never a number."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    source: SubjectRef
    entry: str = Field(min_length=1)
    targets: tuple[SubjectRef, ...] = Field(min_length=1)
    auras_in_range: tuple[SubjectRef, ...] | None = None
    #: #231 M1: per-target save-aura coverage (:class:`AuraCoverage`), for a
    #: holder whose aura covers some of two or more targets. A holder is named
    #: here or in ``auras_in_range``, not both. Null: not stated.
    aura_coverage: tuple[AuraCoverage, ...] | None = None
    #: #231 M1: per-roller range of a roll Reaction's holder
    #: (:class:`ReactionCoverage`), for a holder that could answer saves of
    #: two or more targets (its own among them). Named here or in
    #: ``auras_in_range``, not both. Null: not stated.
    reaction_coverage: tuple[ReactionCoverage, ...] | None = None
    #: For an entry affecting "each enemy" in its area (a Sphinx's roars):
    #: the creatures in the area the GameMaster identifies as the source's
    #: enemies (bystander identification; no allegiance is derived). The
    #: targets must be exactly these. Null for any other entry.
    enemies_in_area: tuple[SubjectRef, ...] | None = None
    #: Issue #211 M2c3: the effect of the committed move just before it, by
    #: the same creature with the same entry (a Trampling Charge's save for
    #: each creature whose space it entered). It is part of that move's use:
    #: it spends no action or use of its own, and on the map its targets are
    #: exactly the creatures the move entered, in the order it entered them.
    follows_move: bool = False
    #: CRD Issue 15d (#231): the targets the GameMaster identifies within 5
    #: feet of the source when its effect reaches them (an empty list: none),
    #: for a rule that turns on it (Retaliation). Null: not stated.
    targets_within_5_feet: tuple[SubjectRef, ...] | None = None
    #: CRD Issue 15d (#231 M1): each pair of a character and a target that
    #: is that character's enemy within 10 feet of it (:class:`EnemyNear`;
    #: an empty list: none).
    enemies_within_10_feet: tuple[EnemyNear, ...] | None = None


class LifecycleAttestation(BaseModel):
    """The GameMaster's attestation about one recovery instance (CRD Issue
    15c, OD-15c-2), never a result: code holds the interval, the thresholds and
    the consequence, and consumes each instance once.

    ``instance_id`` names a Stable recovery instance (``stable_recovery``) or
    a knockout's Unconscious condition instance (``knockout_recovery``).
    ``elapsed_hours`` is the *total* time since that instance began (4: four
    or more), for
    ``stable_recovery`` only; a repeated attestation adds nothing.

    ``rage: elapsed`` (CRD Issue 15d, Owner ruling A of #231) names a standing
    Rage's effect instance and ``elapsed_seconds``, the *total* game time
    since it was entered, exploration and combat alike; code ends it at the
    typed longest duration. It never moves back, and a repeat adds nothing.

    On a poisoned creature's ``end_turn`` (#231 M2), it names that subject's
    Cunning Strike Poisoned instance and ``elapsed_seconds`` since it was
    applied, on the same terms: code ends it at its timed end, with no save.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    instance_id: str = Field(min_length=1)
    elapsed_hours: Literal[1, 2, 3, 4] | None = None
    elapsed_seconds: int | None = Field(default=None, ge=0)


class ItemGrantLine(BaseModel):
    """One kind of item in an :class:`ItemGrantSelection` (#231 M2 gear)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    record_key: str = Field(min_length=1)
    component_key: str | None = None
    quantity: int = Field(default=1, ge=1, le=1000)
    #: A Gaming Set's or Musical Instrument's kind.
    tool_variant: str | None = None


class ItemGrantSelection(BaseModel):
    """The GameMaster's grant of gear in play (#231 M2 gear): gear a
    character legitimately received (found, given, bought from a vendor in
    the fiction), or gear its holdings are missing. Never a setup's standard
    equipment or GameMaster extras. ``grant_key`` names it once for that
    recipient: a second grant under the same key is refused. Items are
    created new and unworn; coins are added to the purse; nothing held is
    changed."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    grant_key: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.:-]+$")
    reason: str = Field(min_length=1, max_length=500, pattern=r"\S")
    recipient: SubjectRef
    items: tuple[ItemGrantLine, ...] = ()
    #: Coins received (``{"gp": 25}``), added to the recipient's currency.
    coins: dict[Literal["cp", "sp", "ep", "gp", "pp"], int] | None = None

    @model_validator(mode="after")
    def _something_granted(self) -> ItemGrantSelection:
        if self.coins is not None and any(
            not 1 <= v <= 1_000_000 for v in self.coins.values()
        ):
            raise ValueError("item_grant: each coin amount is 1 to 1,000,000")
        if not self.items and not self.coins:
            raise ValueError("item_grant: grant items, coins or both")
        return self


_Coins = dict[Literal["cp", "sp", "ep", "gp", "pp"], int]


class PurchaseSelection(BaseModel):
    """A purchase in play (#231 M2 gear): items bought at their table price
    (the typed Adventuring Gear, weapon, armor, tool and Ammunition rows,
    never a negotiated price) from a seller the GameMaster says offers them
    (``available_from``). The buyer hands over ``pays`` from its own purse
    and receives ``change``; their difference must be exactly the price by
    the typed Coin Values. The hero's purchase quotes the Sojourner's own
    request this Turn (``player_request``); a companion's is the
    GameMaster's to manage. ``purchase_key`` names it once for that buyer."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    purchase_key: str = Field(
        min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.:-]+$"
    )
    buyer: SubjectRef
    available_from: str = Field(min_length=1, max_length=300, pattern=r"\S")
    items: tuple[ItemGrantLine, ...] = Field(min_length=1)
    pays: _Coins = Field(min_length=1)
    change: _Coins = Field(default_factory=dict)
    player_request: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def _whole_coins(self) -> PurchaseSelection:
        for coins in (self.pays, self.change):
            if any(not 1 <= v <= 1_000_000 for v in coins.values()):
                raise ValueError("purchase: each coin amount is 1 to 1,000,000")
        return self


class LightSelection(BaseModel):
    """A light source in play (#231 M2 gear, ``light_source``): lit with a
    held Tinderbox (a Lamp or Lantern with a held Oil flask when it has no
    oil left), its burn time the GameMaster's attested total, a Hooded
    Lantern's hood lowered or raised, or a Lamp or Lantern put out."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    mode: Literal["light", "elapsed", "extinguish", "lower_hood", "raise_hood"]
    item_id: UUID
    tinderbox_item_id: UUID | None = None
    fuel_item_id: UUID | None = None


class ThrownSelection(BaseModel):
    """A flask or Net thrown in place of one attack of the Attack action
    (#231 M2 gear, ``thrown_item``): the held item, the creature it is thrown
    at, and the GameMaster's statements that the thrower sees it and how far
    it is."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    item_id: UUID
    target: SubjectRef
    target_seen: StrictBool
    distance_ft: int = Field(ge=0, le=1000)


class GearUseSelection(BaseModel):
    """Gear used on oneself or one's weapon (#231 M2 gear, ``gear_use``):
    drinking Antitoxin, coating a held weapon or ammunition with Basic
    Poison (*pieces* of ammunition), or the GameMaster's attested time one
    has lasted (``elapsed``, with the proposal's ``attestation``; *subject*
    names whose instance it is, such as a creature covered in Oil, when it
    is not the character's own)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    mode: Literal["drink", "coat", "elapsed"]
    item_id: UUID | None = None
    coated_item_id: UUID | None = None
    pieces: int = Field(default=1, ge=1, le=20)
    subject: SubjectRef | None = None


class HazardSelection(BaseModel):
    """Caltrops, Ball Bearings or Oil spread on the ground (#231 M2 gear,
    ``hazard``), off the map only: ``place`` the held item (the GameMaster
    states how far from the placer the area lies and, where the item needs
    it, that the ground is level); ``light`` poured Oil (the GameMaster
    states it is lit); ``enter`` or ``end_turn`` -- the GameMaster states
    that *subject* entered the area or ended its turn in it; ``recover``
    the item (``attestation``: the seconds spent recovering it). *hazard*
    is the placed instance, on *placer*'s sheet (the character if unset).
    No square is ever stated: on a map scene the area is the mapper's."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    mode: Literal["place", "light", "enter", "end_turn", "recover"]
    item_id: UUID | None = None
    distance_ft: int | None = Field(default=None, ge=0, le=1000)
    level_ground: StrictBool | None = None
    hazard: str | None = Field(default=None, min_length=1)
    placer: SubjectRef | None = None
    subject: SubjectRef | None = None


class BurningSelection(BaseModel):
    """Putting out a subject's Burning (#231 M2 gear, ``burning``): its own
    action and Prone (``self``), or the GameMaster's statement that its
    surroundings put it out (``ambient``: doused, submerged)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    subject: SubjectRef
    how: Literal["self", "ambient"]


class NetEscapeSelection(BaseModel):
    """Freeing a creature a thrown Net restrains (#231 M2 gear,
    ``thrown_item``): the Restrained creature, who takes the action (itself
    or a helper), and the GameMaster's statement of the helper's distance."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    restrained: SubjectRef
    escaper: SubjectRef
    distance_ft: int = Field(default=0, ge=0, le=1000)


class BreathWeaponSelection(BaseModel):
    """A Dragonborn's Breath Weapon (#231 M2, ``character-origins.md``:152):
    the shape the player chooses this time, and each creature in that area as
    the GameMaster states it (the scene's geometry, never a result). Each
    makes its own saving throw; the damage is rolled once."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    shape: Literal["cone", "line"]
    targets: tuple[SubjectRef, ...] = Field(min_length=1)


class ChannelDivinitySelection(BaseModel):
    """A Paladin's Channel Divinity (#231 M2, ``classes.md``:5586-5601,
    :5968-5974; :mod:`afterworlds.pipeline.rpg.channel_divinity`): Divine
    Sense ``start`` (its Bonus Action and a use) or ``detect`` while it
    stands, each with ``within_range``, the GameMaster's statement of the
    creatures within its range (an empty list: none; the engine discloses
    only those of its creature types); Sacred Weapon ``end`` at will; either
    one's ``elapsed`` time, with ``attestation``. Sacred Weapon starts with
    ``weapon_attack.sacred_weapon``. ``hallowed``: with ``within_range``,
    the GameMaster's statement of the consecrated or desecrated places and
    objects within the same radius (an empty list: none)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    effect: Literal["divine_sense", "sacred_weapon"]
    step: Literal["start", "detect", "end", "elapsed"] = "start"
    within_range: tuple[SubjectRef, ...] | None = None
    hallowed: (
        tuple[
            tuple[Literal["consecrated", "desecrated"], Literal["place", "object"]],
            ...,
        ]
        | None
    ) = None


class RestActivity(BaseModel):
    """The GameMaster's attestation of what a resting character did (CRD
    Issue 15d, #231), never a result: code holds the typed bounds
    (``rest_activity``, ``rest_alternative``, the exertion interruption's
    hours) and the consequence. Each field is named only where a typed rule
    reads it.

    * ``sleep_seconds`` / ``light_activity_seconds`` — over the whole Long
      Rest, at ``finish``;
    * ``trance_seconds`` — an Elf's Long Rest finished in trance, at
      ``finish``;
    * ``beyond_light_activity`` — whether a Short Rest saw anything more
      strenuous than light activity, at ``finish``;
    * ``exertion_seconds`` — the exertion that stopped a Long Rest, at
      ``interrupt``.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    sleep_seconds: int | None = Field(default=None, ge=0)
    light_activity_seconds: int | None = Field(default=None, ge=0)
    trance_seconds: int | None = Field(default=None, ge=0)
    beyond_light_activity: bool | None = None
    exertion_seconds: int | None = Field(default=None, ge=0)


class ContestParticipant(BaseModel):
    """One participant of a generic contest (ADR-015b Group 17), as the
    GameMaster selects it: a subject, the ability of its check and optionally
    a skill that ability governs. ``roll_hidden``: the participant's dice and
    numbers are hidden from the player (a backend hidden roll)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    subject: SubjectRef
    ability: str
    skill: str | None = None
    roll_hidden: bool = False


class ContestSelection(BaseModel):
    """The GameMaster's selections for one ``contest`` (ADR-015b Group 17):
    identities only. Code derives every number, compares the totals (the
    higher wins; equal totals preserve the prior situation) and applies no
    effect. ``counterpart_perceived``: the acting character perceives the
    opposition; when it does not, the player sees an ordinary check."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    initiator: ContestParticipant
    resister: ContestParticipant
    stakes: str = Field(min_length=1)
    counterpart_perceived: bool = True


class NewCombatant(BaseModel):
    """A combatant the story or map knows and the engine does not yet (CRD
    Issue 15d, Owner decision of 2026-12-06): an individual entering combat
    with no mechanical instance. The GameMaster names the stat block it uses
    (``template``, an accepted creature record of the story's Rules Package),
    what it is called, and whether this individual is treated like a
    character at 0 Hit Points (the source's per-monster exception).
    ``subject`` is the placeholder the same selection's lists name it by;
    code replaces it with the individual's permanent id before anything is
    read. Identities only: code reads every number from the stat block."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    subject: SubjectRef
    name: str = Field(min_length=1, max_length=120)
    template: str = Field(min_length=1)
    treat_as_character: bool = False


class TokenBinding(BaseModel):
    """A combatant who already stands on the scene's map as a token the story
    placed (CRD Issue 15d): the map lists that token as ``story:<token>``,
    with no mechanical instance behind it. ``subject`` is the combatant it is
    (a newcomer's placeholder, or a creature the scene lists that has no
    token), and ``token`` the token's id on that map. ``map_id`` is
    code-owned: the map the GameMaster was shown, set before anything is
    read; whatever a model put there is overwritten."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    subject: SubjectRef
    token: str = Field(min_length=1)
    map_id: UUID | None = None


class BystanderSize(BaseModel):
    """The GameMaster's private determination of one map token's size where
    a turn's end in a shared space turns on it (CRD Issue 15d, #231 M2;
    Owner decision A, 1 January 2027; ADR-015b 15b-56): a story-placed token
    (``story:<token>``), which has no instance behind it, or an instance
    whose stat block prints more than one size and records none. Asked for
    on demand (``determine_sizes``), never proposed; the engine applies
    what follows. ``token`` is the token's id on the map, ``basis`` the
    established facts relied on. ``map_id`` and ``ref`` are code-owned: the
    map the Turn read and the token's ref there. Backend and GameMaster
    only: it never reaches a party surface, the Writer, a log or an error."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    token: str = Field(min_length=1)
    size: Literal["tiny", "small", "medium", "large", "huge", "gargantuan"]
    basis: str = Field(min_length=1, max_length=400)
    map_id: UUID | None = None
    ref: str | None = Field(default=None, min_length=1)


class HitDefense(BaseModel):
    """The GameMaster's scene facts for an attacked character's defensive
    Reaction (#231 M2): whether it can see the attacker (Uncanny Dodge), and
    the creatures it can see within the redirect's range (Deflect Attacks:
    5 feet after a melee attack; 60 feet, not behind Total Cover, after a
    ranged one; an empty list: none). Facts only: the choice is the
    defender's, asked after the damage."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    sees_attacker: StrictBool
    redirect_within: tuple[SubjectRef, ...] = ()


class ConditionSourceSight(BaseModel):
    """The GameMaster's statement, for where and when one roll is made,
    whether *source* (a condition's recorded source, such as the source of
    fear) is within *subject*'s line of sight (CRD Issue 15d, #231 M2;
    Frightened, ``rules-glossary.md``:820). Code decides what follows from
    it; the scene's map refuses a statement its geometry contradicts."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    subject: SubjectRef
    source: SubjectRef
    in_line_of_sight: StrictBool


class GrappleEnd(BaseModel):
    """The selections of ``escape_grapple`` or ``release_grapple`` (#231 M2
    P1-04, ``glossary.grappling/ending_a_grapple``): the grapple, by its
    Grappled subject and its grappler. *skill*: an escape's check, the
    escapee's own choice: stated by the GameMaster for a companion or a
    creature, never for the Sojourner's hero, who is asked."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    grappled: SubjectRef
    grappler: SubjectRef
    skill: Literal["athletics", "acrobatics"] | None = None


class HelpSelection(BaseModel):
    """The selections of a ``help`` (#231 M2 everyday, ``glossary.help``):
    the option taken; for ``attack_roll`` the enemy distracted, the
    GameMaster's statement that it is within 5 feet of the helper, and the
    helper's allies as the GameMaster identifies them (code derives no
    allegiance): the next attack roll by one of them against that enemy has
    Advantage."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    option: Literal["attack_roll", "ability_check"]
    enemy: SubjectRef | None = None
    enemy_within_5_feet: StrictBool | None = None
    allies: tuple[SubjectRef, ...] = ()
    #: ``ability_check`` (C28): the helper's chosen proficiency, a skill or a
    #: tool (``record/component``); the one ally's next check with it has
    #: Advantage.
    skill: str | None = None
    tool: str | None = None

    @field_validator("allies", mode="before")
    @classmethod
    def _no_allies(cls, value: object) -> object:
        return () if value is None else value


class HideObserver(BaseModel):
    """One enemy's material facts for a ``hide`` (#231 M2 everyday): the
    cover the hider has against it, the distance between them, and, for a
    creature whose senses decide it (they are untyped), whether it can see
    the hider. Code computes a character's sight from its recorded senses
    and refuses a statement it or the scene's map contradicts."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    enemy: SubjectRef
    cover: CoverDegree | None = None
    distance_ft: int | None = Field(default=None, ge=0)
    sees: StrictBool | None = None
    #: A Heavily Obscured space (fog) between the enemy and the hider: its
    #: sight is then stated (``sees``) unless its Blindsight reaches.
    through_heavily_obscured: StrictBool | None = None


class PerceptionSight(BaseModel):
    """What a Wisdom (Perception) check looks at (#231 M2 everyday,
    ``glossary.lightly_obscured``): the light at that space, or ``None``
    where the check does not rely on sight (listening, smelling), and the
    distance where a sense's range decides."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    light: LightLevel | None
    distance_ft: int | None = Field(default=None, ge=0)
    #: A Heavily Obscured space (fog) between the seeker and that space.
    through_heavily_obscured: StrictBool | None = None


class HideSelection(BaseModel):
    """The GameMaster's statements for a ``hide`` (#231 M2 everyday,
    ``glossary.hide``): what conceals the hider, the light at its space, and
    every enemy present (each must be unable to see it, judged per observer
    from ``observers``). ``by``: the action, or a Bonus Action a gained
    feature grants (Cunning Action). ``hider``: a creature hiding (the
    acting character otherwise), its roll hidden."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    concealment: Literal["three_quarters_cover", "total_cover", "heavily_obscured"]
    enemies: tuple[SubjectRef, ...] = ()
    by: Literal["action", "bonus_action"] = "action"
    hider_light: LightLevel | None = None
    observers: tuple[HideObserver, ...] = ()
    hider: SubjectRef | None = None


class FindSelection(BaseModel):
    """A ``search`` by an enemy creature for a hidden character (#231 M2
    everyday): its Wisdom (Perception) check against the total the hider
    recorded; a success finds it, ending its hiding."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    seeker: SubjectRef
    hider: SubjectRef
    #: Noticed without looking: the seeker's Passive Perception (no die, no
    #: action) against the recorded total, ``glossary.passive_perception``.
    passive: StrictBool = False


class SunlightCall(BaseModel):
    """The GameMaster's determination of whether creatures are in sunlight
    where and when they roll: as they enter a fight (``encounter.sunlight``)
    or as they make a later saving throw or contest check (a proposal's own
    ``sunlight``) (CRD Issue 15d, Owner ruling of 2026-12-06):
    ``subjects`` are the creatures who share one position and time, and
    ``exposure`` what the established conditions there say (location,
    shelter, time of day, active spell effects): ``sunlight``, ``none``,
    ``ambiguous`` when they leave it entirely open (code then flips one fair
    coin for the call), or ``established`` when the circumstances are those
    of a finding the encounter already records for ``same_as``, which is
    reused, coin included. ``basis`` states the conditions relied on; it is
    kept with the finding and never reaches a player surface."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    subjects: tuple[SubjectRef, ...] = Field(min_length=1)
    exposure: Literal["sunlight", "none", "ambiguous", "established"]
    basis: str = Field(min_length=1, max_length=400)
    same_as: SubjectRef | None = None

    @model_validator(mode="after")
    def _shape(self) -> Self:
        if (self.exposure == "established") != (self.same_as is not None):
            raise ValueError(
                "same_as names the recorded finding an established exposure reuses"
            )
        return self


class SteedRiding(BaseModel):
    """The GameMaster's contextual fact whether anyone rides a creature its
    spell made a steed (*Find Steed*: "functions as a controlled mount while
    you ride it"), from what the story has established, as it enters a fight
    or as its turn begins (#231 M1, Owner Decision 2026-12-05 D2 a). Unridden,
    with its creator capable, it takes its own turn on its creator's count,
    the tie ordered as any other; ridden, it is refused, since controlled
    mount movement is not executed. An Incapacitated creator governs either
    way. Kept with the operation's provenance, never on a player surface."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    steed: SubjectRef
    ridden: StrictBool


class EncounterSelection(BaseModel):
    """What the GameMaster names when combat starts (issue #211 M2, ADR-015b
    15b-48): every combatant; those surprised by the start (``glossary.
    surprise``: Disadvantage on Initiative); and ``tie_order``, every
    combatant in the order the GameMaster puts them when their Initiative
    ties (``play.combat`` › ties: the GameMaster decides among tied monsters
    and between a monster and a character). Identities only: code rolls every
    Initiative and orders them.

    For a ``join_encounter`` (CRD Issue 15d) ``combatants`` are those joining
    the fight under way, and ``tie_order`` names everyone in it afterwards.
    ``newcomers`` are the combatants with no mechanical instance yet, and
    ``tokens`` those the story already placed on the map. ``sunlight`` says
    whether each combatant whose stat block turns on it is in sunlight
    (:class:`SunlightCall`). ``riding`` says whether anyone rides each
    arriving steed (:class:`SteedRiding`). ``unseen`` is
    code-owned: the combatants whose token the map hides from the party, set
    from the map before anything is read; whatever a model put there is
    overwritten."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    combatants: tuple[SubjectRef, ...] = Field(min_length=1)
    surprised: tuple[SubjectRef, ...] = ()
    tie_order: tuple[SubjectRef, ...] = ()
    newcomers: tuple[NewCombatant, ...] = ()
    tokens: tuple[TokenBinding, ...] = ()
    sunlight: tuple[SunlightCall, ...] = ()
    riding: tuple[SteedRiding, ...] = ()
    unseen: tuple[SubjectRef, ...] = ()


class CreatureMoveSelection(BaseModel):
    """What the GameMaster names for one ``creature_move`` (issue #211
    M2b3c1): a creature it controls moving on its own encounter turn, along
    squares of the scene's map, optionally with the Dash or Disengage action.
    The squares are waypoints: the engine walks from the creature's square
    through each in order, filling any gap with the cheapest legal steps.
    Identities only: code prices the move, spends the movement and the
    action, and refuses a route the creature can't make."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    mover: SubjectRef
    route: tuple[str, ...] = Field(min_length=1)
    dash: bool = False
    disengage: bool = False
    #: The party's tokens the creature knows are where they stand: seen,
    #: heard or scented, the GameMaster's call (Owner, 2026-12-01). The
    #: creature knows its own terrain; any other party token on its way is
    #: one it doesn't know of, and stops it there.
    aware_of: tuple[str, ...] = ()
    #: Issue #211 M2b3c2 (ADR-015b 15b-45): when the route leaves the reach
    #: of the Sojourner's own character, who may take an Opportunity Attack,
    #: whether the creature keeps going along the rest of its route after
    #: that attack hits it (``keep_going``) or stops where it was hit
    #: (``stop``): the GameMaster's choice, made with the move. A miss or a
    #: declined attack changes nothing, and a hit that does more than take
    #: Hit Points (a condition, an effect, 0 Hit Points) ends the move there.
    #: Required for such a route; null otherwise.
    after_hit: Literal["keep_going", "stop"] | None = None
    #: Issue #211 M2c3 (ADR-015b 15b-46): the printed entry whose movement
    #: this is, for committed movement (the Centaur Trooper's Trampling
    #: Charge). Code holds the entry's terms: the movement it grants, the
    #: spaces it may pass through, its exemption from Opportunity Attacks, and
    #: that it continues on its own past an interruption. Null for an
    #: ordinary move.
    entry: str | None = Field(default=None, min_length=1)
    #: #231 M2 (M2-DSH-01): a classed companion's Dash or Disengage taken as
    #: its Bonus Action, through a feature its rules type as granting it
    #: (Cunning Action, Adrenaline Rush); the GameMaster's choice. Otherwise
    #: each takes the action.
    bonus_action: bool = False
    #: #231 M2 party lane: a classed companion Monk's Step of the Wind for a
    #: Focus Point (Dash and Disengage as one Bonus Action, jump distance
    #: doubled), the GameMaster's explicit choice; never inferred from
    #: ``bonus_action`` with both actions. One Point per turn.
    focus_step: bool = False
    #: #231 M2 (grapple lane): a creature the mover grapples that it drags
    #: along (``glossary.grappled › movable``), the GameMaster's choice made
    #: with the move. Code checks the grapple and prices each foot's extra
    #: cost. Null: nothing dragged, and a move out of a grapple's range is
    #: refused until the grapple is released or the creature dragged.
    drag: SubjectRef | None = None

    @model_validator(mode="after")
    def _committed_terms(self) -> Self:
        if self.bonus_action and not (self.dash or self.disengage):
            raise ValueError("bonus_action pays for a Dash or Disengage")
        if self.entry is not None and (
            self.dash or self.disengage or self.after_hit is not None
        ):
            raise ValueError(
                "a committed move (entry) takes no Dash or Disengage, and it "
                "continues on its own past a hit, so it names no after_hit"
            )
        return self


class ReadySelection(BaseModel):
    """What the GameMaster names when a combatant readies an action on its
    own encounter turn (issue #211 M2c, ADR-015b 15b-43): the squares of the
    scene's map a creature entering triggers it (``by``: only that one), and
    the response. The Sojourner's character (``holder`` left out) readies an
    attack with a weapon it carries or shutting an open door; a creature the
    GameMaster controls (``holder``) readies one of its printed attack
    entries (``entry``). Identities only: code checks the squares, door and
    entry, spends the holder's action and holds the Ready until the start of
    its next turn."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    squares: tuple[str, ...] = Field(min_length=1)
    by: SubjectRef | None = None
    holder: SubjectRef | None = None
    response: Literal["attack", "close_door"]
    weapon_item_id: UUID | None = None
    entry: str | None = Field(default=None, min_length=1)
    door_id: str | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def _one_response(self) -> Self:
        if self.holder is not None and self.holder.kind != "creature":
            raise ValueError("a Ready's holder, when named, is a creature")
        attack = self.response == "attack"
        creature = self.holder is not None
        if (attack and not creature) != (self.weapon_item_id is not None):
            raise ValueError(
                "the Sojourner's character readies an attack with its weapon, "
                "and only it names one"
            )
        if (attack and creature) != (self.entry is not None):
            raise ValueError(
                "a creature readies an attack with its entry, and only it names one"
            )
        if (self.response == "close_door") != (self.door_id is not None):
            raise ValueError("a readied door names its door, and only it does")
        return self


class RetaliationJudgment(BaseModel):
    """The GameMaster's judgment on the Sojourner's offered Retaliation (CRD
    Issue 15d, #231 Owner choice A): whether its source exceptionally remains
    hidden from their character as they strike back, judged from the SRD and
    the circumstances (an attack normally gives away its location); whether
    the source can't see their character (``unseen_by_source``); and
    ``basis``, the private reason. A hidden roll is not a reason. One
    judgment per trigger, whatever is offered. Backend only: recorded with
    the Reaction for audit, never shown."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    source_remains_hidden: StrictBool
    unseen_by_source: StrictBool
    basis: str = Field(min_length=1, max_length=400)
    #: #231 M2: the creature's own choice of save (rules-glossary.md:1499,
    #: 1501) if the character Shoves or Grapples it instead, for the Unarmed
    #: Strike ways the engine adds to the offer (:func:`.retaliation.expand`).
    target_save: Literal["strength", "dexterity"] | None = None


class RollProposal(BaseModel):
    """A single roll proposed by the adjudication pass model.

    Schema-level invariant: no result, DC, or numeric modifier field exists.
    A model cannot author a trust-relevant number because the schema provides
    no field to embed one.  ``difficulty_reference_note`` is a non-authoritative
    textual hint only — it is never used as a DC by the adapter.
    """

    model_config = ConfigDict(extra="forbid")

    check_label: str
    subsystem_tag: str
    skill_or_attribute_label: str | None = None
    visible_modifier_note: str | None = None
    difficulty_reference_note: str | None = None
    visibility: RollVisibility
    #: CRD Issue 15c: the roster operation the GameMaster selects, and the
    #: code-admitted identity it selects (``record_key/component_key``). These
    #: are identities, never numbers; code validates both and derives every
    #: value. The labels above are display text only.
    operation: str | None = None
    check_identity: str | None = None
    #: Closed-vocabulary selections an operation may need, validated in code:
    #: the ability and skill of a difficulty check, the Typical DC identity
    #: the GameMaster selects, and the tool activity of a tool check, with
    #: the kind of a Gaming Set or Musical Instrument used.
    ability: str | None = None
    skill: str | None = None
    difficulty: str | None = None
    tool_activity: str | None = None
    tool_variant: str | None = None
    #: #231 M2 (party contract K-03): ``None``, the hero acts; else the open
    #: classed companion (kind ``character``) the GameMaster runs, acting in
    #: an operation of ``capability.COMPANION_OPERATIONS`` only.
    actor: SubjectRef | None = None
    #: The selections of a ``weapon_attack`` (CRD Issue 15c).
    weapon_attack: WeaponAttackSelection | None = None
    #: The one subject an operation names: whose turn ``begin_turn`` or
    #: ``end_turn`` marks, whom ``stabilize`` aids, or whose recovery an
    #: attestation concerns (CRD Issue 15c).
    subject: SubjectRef | None = None
    #: An elapsed-time or completion attestation (OD-15c-2).
    attestation: LifecycleAttestation | None = None
    #: #231 M2: on an ``end_turn`` only, the attested time of each further
    #: timed condition whose save repeats then (two Cunning Strike Poisons,
    #: each with its own duration), one per instance beside ``attestation``.
    attestations: tuple[LifecycleAttestation, ...] | None = Field(
        default=None, min_length=1
    )
    #: The selections of a ``creature_attack`` (CRD Issue 15c).
    creature_attack: CreatureAttackSelection | None = None
    #: The selections of a ``creature_save_effect`` (CRD Issue 15c).
    creature_save_effect: CreatureSaveEffectSelection | None = None
    #: For ``creature_species`` (CRD Issue 15c, bounded species input): the
    #: accepted species record the scene offers for ``subject``. An identity
    #: from code-generated options, validated in code.
    species: str | None = None
    #: The selections of a ``contest`` (CRD Issue 15b, ADR-015b Group 17).
    contest: ContestSelection | None = None
    #: The selections of a ``start_encounter`` (issue #211 M2).
    encounter: EncounterSelection | None = None
    #: Issue #211 M2b (ADR-015b 15b-42, 15b-44): the Opportunity Attack
    #: trigger, from the scene's code-checked list, that a ``creature_attack``
    #: takes as its reactor's Reaction or a ``decline_reaction`` declines.
    #: On a ``weapon_attack`` (issue #211 M2b3c2): ``opportunity_attack:``
    #: and the mover's token id, the Sojourner's own Opportunity Attack
    #: offered on the creature move just before it, which they choose. On a
    #: ``weapon_attack`` or ``close_door`` (issue #211 M2c): ``ready:`` and
    #: the mover's token id, the response of the Sojourner's Ready offered
    #: on the creature move just before it. On a ``weapon_attack`` (CRD
    #: Issue 15d, #231): ``retaliation:`` and the damaging creature's subject
    #: id, the Sojourner's Retaliation offered right after that creature's
    #: attack or effect on their character, which they choose.
    reaction_to: str | None = Field(default=None, min_length=1)
    #: CRD Issue 15d (#231 Owner choice A): on an offered Retaliation, the
    #: GameMaster's judgment (required there, null everywhere else).
    retaliation: RetaliationJudgment | None = None
    #: The selections of a ``creature_move`` (issue #211 M2b3c1).
    creature_move: CreatureMoveSelection | None = None
    #: The selections of a ``ready`` (issue #211 M2c).
    ready: ReadySelection | None = None
    #: CRD Issue 15d (Owner ruling of 2026-12-06): for an operation other
    #: than an entry, the GameMaster's determination, for where and when this
    #: roll is made, of each creature whose saving throw or contest check in
    #: it turns on sunlight. Never the entry finding read back: conditions
    #: are determined for the roll, and reassessed when they changed.
    sunlight: tuple[SunlightCall, ...] = ()
    #: CRD Issue 15d (#231 M2): for a roll a condition's source-sight
    #: qualifier governs (Frightened), whether each source is within each
    #: such roller's line of sight (:mod:`.pipeline.rpg.condition_qualifiers`).
    source_sight: tuple[ConditionSourceSight, ...] = ()
    #: #231 M2 P1-04: the grapple ``escape_grapple``/``release_grapple`` ends.
    grapple_end: GrappleEnd | None = None
    #: #231 M2 everyday: the selections of a ``help`` (:mod:`.pipeline.rpg.everyday`).
    help: HelpSelection | None = None
    #: #231 M2 everyday: for ``dodge``, how it is taken: with the action, or
    #: as a Monk's Patient Defense for Focus (Disengage and Dodge as one Bonus
    #: Action) (:mod:`.pipeline.rpg.dodge`). ``None`` reads as ``action``.
    dodge_by: Literal["action", "patient_defense"] | None = None
    #: #231 M2 everyday: for ``hide`` (:mod:`.pipeline.rpg.hide`).
    hide: HideSelection | None = None
    #: #231 M2 everyday: for ``hide`` instead of ``hide``: the GameMaster
    #: attests the acting character's hiding ended this way (no die).
    stop_hiding: (
        Literal["makes_sound_louder_than_whisper", "casts_spell_with_verbal_component"]
        | None
    ) = None
    #: #231 M2 everyday: for ``search``, an enemy creature seeking a hidden
    #: character; without it, the acting character's own Search (a Wisdom
    #: check with ``ability``, ``skill`` and ``difficulty``).
    find: FindSelection | None = None
    #: #231 M2 everyday: a Wisdom (Perception) check's sight, required where
    #: vision is typed (:func:`.pipeline.rpg.vision.perception_sources`).
    perception_sight: PerceptionSight | None = None
    #: CRD Issue 15d: for ``rage``, the acting character enters its Rage, or
    #: extends it with a Bonus Action on its next turn at the player's
    #: explicit direction (never assumed), or the GameMaster attests the
    #: game time elapsed since it was entered (``elapsed``, with
    #: ``attestation``), or the player changes whether attacks extend the
    #: standing Rage (``elect``: asked through the decision source).
    rage: Literal["enter", "extend", "elapsed", "elect"] | None = None
    #: #231 M2 (:mod:`.pipeline.rpg.species_traits`): for ``species_trait``,
    #: the acting character's own active species trait at the player's
    #: explicit direction: Draconic Flight or Large Form (``start`` with its
    #: Bonus Action, ``end`` at will, or the GameMaster's ``elapsed``
    #: attestation of its total time, with ``attestation``), or Adrenaline
    #: Rush (the Dash action as a Bonus Action, with its Temporary Hit Points).
    species_trait: (
        Literal[
            "draconic_flight",
            "large_form",
            "adrenaline_rush",
            "stonecunning",
            "clouds_jaunt",
        ]
        | None
    ) = None
    species_trait_step: Literal["start", "end", "elapsed"] | None = None
    #: For starting Large Form: the GameMaster's statement that the character
    #: is in a big enough space to become Large.
    space_for_size: StrictBool | None = None
    #: For Cloud's Jaunt (off the map): the GameMaster's statement that the
    #: destination is an unoccupied space the character can see, within the
    #: benefit's typed distance.
    jaunt_destination: StrictBool | None = None
    #: #231 M2: for Cloud's Jaunt touching a grapple (the character grappled,
    #: or grappling a creature read this Turn), the GameMaster's statement of
    #: the other creature of each grapple the destination leaves beyond the
    #: grapple's range (it ends); every grapple not named stays within range.
    #: Empty: none ends. Required while such a grapple exists.
    jaunt_out_of_reach: tuple[SubjectRef, ...] | None = None
    #: #231 M2: for ``breath_weapon``, the shape and the creatures in its area.
    breath_weapon: BreathWeaponSelection | None = None
    #: #231 M2 Paladin: for ``channel_divinity``, Divine Sense or Sacred
    #: Weapon's step (:class:`ChannelDivinitySelection`).
    channel_divinity: ChannelDivinitySelection | None = None
    #: CRD Issue 15d: for ``rest``, the step of the acting character's one
    #: rest in progress (code names it; ``attestation.instance_id`` names it
    #: back): ``start`` it, attest an ``interrupt`` and the time rested
    #: before it, ``resume`` a Long Rest, ``finish`` it after the time rested,
    #: or ``abandon`` it with no benefit.
    rest_step: Literal["start", "interrupt", "resume", "finish", "abandon"] | None = (
        None
    )
    #: For ``start`` only: which rest.
    rest: Literal["short", "long"] | None = None
    #: For ``interrupt``: what stopped it, when the application did not
    #: itself record it (a spell other than a cantrip, an hour's exertion).
    rest_interruption: (
        Literal[
            "rolling_initiative",
            "casting_spell_other_than_cantrip",
            "taking_damage",
            "physical_exertion",
        ]
        | None
    ) = None
    #: For a step that confers a Short Rest's benefits: the player's own
    #: decision whether the character spends Hit Point Dice (asked, never
    #: assumed).
    hit_point_dice: Literal["spend", "decline"] | None = None
    #: For a step that confers a rest's benefits with optional changes the
    #: engine names (a Weapon Mastery choice, prepared spells, a lineage
    #: cantrip): the player's own answer, ``decline`` to keep everything.
    rest_options: Literal["decline", "take"] | None = None
    #: #231 M2 D4: for ``healing_item``, the held item drunk or administered.
    healing_item_id: UUID | None = None
    #: #231 M2 D4: for ``lay_on_hands`` and ``healing_item`` on another
    #: creature, the GameMaster's statement that it is within the source's
    #: distance (a touch: the user's reach; a potion: 5 feet). The scene's map
    #: refuses a statement it contradicts.
    recipient_within: StrictBool | None = None
    #: #231 M2 D4: for a Healer's Kit, the Utilize action as the player takes
    #: it: ``bonus_action`` only with a feature that grants it (Fast Hands).
    utilize_as: Literal["action", "bonus_action"] | None = None
    #: #231 M2: for an attack on a character holding a typed defensive
    #: Reaction (Uncanny Dodge, Deflect Attacks), the GameMaster's scene
    #: facts (:mod:`afterworlds.pipeline.rpg.hit_defense`).
    hit_defense: HitDefense | None = None
    #: #231 M2 gear (:mod:`afterworlds.pipeline.rpg.don_doff`): for
    #: ``don_doff``, the armor or Shield the acting character holds
    #: (``armor_item_id``) and what happens to it: ``don`` or ``doff`` begins
    #: (a Shield's is done at once with the Utilize action); ``elapsed`` is
    #: the GameMaster's attestation of the total time spent on a change in
    #: progress (``attestation``, outside a tracked encounter only);
    #: ``abandon`` stops one, nothing changed.
    don_doff: Literal["don", "doff", "elapsed", "abandon"] | None = None
    armor_item_id: UUID | None = None
    #: #231 M2 gear: on a check, a held item the GameMaster judges the
    #: fiction lets the check use (a Crowbar's leverage, an accurate Book on
    #: the topic, a Map of the place); its typed benefit applies, or the check
    #: refuses (:mod:`afterworlds.pipeline.rpg.gear_aid`).
    aid_item_id: UUID | None = None
    #: #231 M2 gear: for ``purchase``, a purchase in play at table price
    #: (:mod:`afterworlds.pipeline.rpg.purchase`).
    purchase: PurchaseSelection | None = None
    #: #231 M2 gear: for ``light_source`` (:mod:`...pipeline.rpg.light`).
    light: LightSelection | None = None
    #: #231 M2 gear: for ``thrown_item`` (:mod:`...pipeline.rpg.thrown`).
    thrown: ThrownSelection | None = None
    #: #231 M2 gear: for ``thrown_item``, freeing a creature from a Net.
    net_escape: NetEscapeSelection | None = None
    #: #231 M2 gear: for ``burning`` (:mod:`...pipeline.rpg.burning`).
    burning: BurningSelection | None = None
    #: #231 M2 gear: for ``gear_use`` (:mod:`...pipeline.rpg.gear_use`).
    gear_use: GearUseSelection | None = None
    #: #231 M2 gear: for ``hazard`` (:mod:`...pipeline.rpg.hazards`).
    hazard: HazardSelection | None = None
    #: #231 M2 gear: for ``item_grant``, the GameMaster's grant of gear a
    #: character legitimately received in play, or repair of gear missing
    #: from its holdings (:mod:`afterworlds.pipeline.rpg.item_grant`).
    item_grant: ItemGrantSelection | None = None
    #: For ``finish`` and an exertion ``interrupt``: what the character did
    #: while resting, as the GameMaster attests it.
    rest_activity: RestActivity | None = None
    #: CRD Issue 15d: for ``begin_turn``, the story's save-affecting aura
    #: holders whose aura covers the subject's death save (an empty list:
    #: none). An operation with a selection names them in it. #231 M1 (WS-D):
    #: also the combatants whose start-of-turn aura reaches the subject, or
    #: whose Aura of Authority covers a roller as its ally (range and ally
    #: evidence, :func:`.prose_holds.check_covering`).
    auras_in_range: tuple[SubjectRef, ...] | None = None
    #: #231 M1: for a ``contest`` (two rollers, no selection), per-roller
    #: range of a roll Reaction's holder (:class:`ReactionCoverage`), as a
    #: save effect's ``reaction_coverage``. Named here or in
    #: ``auras_in_range``, not both. Null: not stated.
    reaction_coverage: tuple[ReactionCoverage, ...] | None = None
    #: #231 M1: for ``begin_turn`` of a steed its spell made, whether anyone
    #: rides it now (:class:`SteedRiding`); not needed while its creator is
    #: Incapacitated.
    riding: tuple[SteedRiding, ...] = ()
    #: #231 M2 AC3: for ``second_wind``, Tactical Shift's half-Speed move
    #: without provoking Opportunity Attacks (:mod:`.pipeline.rpg.athlete`),
    #: as ``WeaponAttackSelection``'s ``athlete_route`` / ``athlete_move``.
    tactical_route: tuple[str, ...] | None = Field(default=None, min_length=1)
    tactical_move: StrictBool | None = None
    #: CRD Issue 15d (#231 M2, ADR-015b 15b-56), code-owned on ``end_turn``:
    #: the sizes the GameMaster determined on demand for this end
    #: (:class:`BystanderSize`), and the other creature instances standing on
    #: the Turn's map, read as possible sharers of its space. Never proposed:
    #: whatever a model put here is discarded before anything is read.
    bystander_sizes: tuple[BystanderSize, ...] = ()
    bystanders: tuple[SubjectRef, ...] = ()

    @field_validator("sunlight", "riding", "source_sight", mode="before")
    @classmethod
    def _no_calls(cls, value: object) -> object:
        return () if value is None else value

    @model_validator(mode="after")
    def _further_attestations(self) -> Self:
        if self.attestations is not None and (
            self.operation != "end_turn" or self.attestation is None
        ):
            raise ValueError(
                "attestations times further conditions on an end_turn, beside "
                "attestation"
            )
        if (
            self.tactical_route is not None or self.tactical_move is not None
        ) and self.operation != "second_wind":
            raise ValueError("Tactical Shift's move is stated on a second_wind only")
        if self.tactical_route is not None and self.tactical_move is not None:
            raise ValueError(
                "Tactical Shift's move is tactical_route on a map, tactical_move "
                "off it (or false, declined), not both"
            )
        if (self.bystander_sizes or self.bystanders) and self.operation != "end_turn":
            raise ValueError("bystander sizes and bystanders are an end_turn's")
        return self


class CharacterKnowledge(BaseModel):
    """The GameMaster's judgment whether the Sojourner's character knows of a
    defeat or a helper's part in it, with ``anchor``: where in the story it
    was learned, or why it is still secret. Nothing seen or unseen at
    Initiative settles it. Private; it decides only how an out-of-character
    question about the award is answered (``encounter_rewards``
    "Disclosure")."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    known: StrictBool
    anchor: str = Field(min_length=1, max_length=400)


class EncounterHelper(BaseModel):
    """A party member the GameMaster determined materially helped win an
    encounter (#231 policy B): the character or a creature (a companion, or
    any ally, one that fell in the fight included, even to the party's own
    blow), support that dealt no damage included. ``contribution`` is the
    GameMaster's private account of how, kept for review."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Literal["character", "creature"]
    subject_id: UUID
    contribution: str = Field(min_length=1, max_length=400)
    knowledge: CharacterKnowledge | None = None


class EncounterDefeat(BaseModel):
    """A creature the party defeated in an encounter: ``killed`` (code
    proves its death within the encounter), or ``neutralized`` while alive
    (knocked out, surrendered, captured), which the GameMaster determines
    under the SRD. ``rationale`` is the GameMaster's private account, kept
    for review. ``renewed``: the GameMaster's determination, also private,
    that a creature whose earlier defeat was already paid became a threat
    again before this encounter; required for such a creature, refused for
    any other."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Literal["creature"]
    subject_id: UUID
    outcome: Literal["killed", "neutralized"]
    rationale: str = Field(min_length=1, max_length=400)
    renewed: str | None = Field(default=None, min_length=1, max_length=400)
    knowledge: CharacterKnowledge | None = None


class EncounterExclusion(BaseModel):
    """A creature that died in an encounter that the GameMaster determined
    the party did not materially defeat and that did not help (#231): one
    an independent side alone overcame, or a bystander or ally that fell
    without helping. It is neither priced nor paid; ``rationale`` is the
    GameMaster's private account, kept for review."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Literal["creature"]
    subject_id: UUID
    rationale: str = Field(min_length=1, max_length=400)


class ExperienceAwardProposal(BaseModel):
    """The GameMaster's award of Experience Points to the Sojourner's
    character (CRD Issue 15d). ``challenge``: a challenge overcome or an
    adventure completed (``rules-glossary.md`` "Experience Points"), the
    amount the GameMaster's judgment, added with the delivered Turn, once.
    ``creatures``: an ended encounter's reward for the creatures defeated in
    it, whose values their stat blocks fix (``monsters.md`` "Experience
    Points", C16), never the GameMaster's amount. The GameMaster names every
    creature ``defeated`` and every party member among the ``helpers`` (#231
    policy B), and every other creature that died in the fight as
    ``excluded``; code finds the ended encounter they fought in, proves and
    pools the defeats and divides the pool equally among the helpers,
    rounded down once (``pipeline.rpg.encounter_rewards``), or refuses."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    basis: Literal["challenge", "creatures"]
    amount: StrictInt | None = Field(default=None, ge=1)
    helpers: tuple[EncounterHelper, ...] = ()
    defeated: tuple[EncounterDefeat, ...] = ()
    excluded: tuple[EncounterExclusion, ...] = ()
    reason: str = Field(min_length=1, max_length=400)

    @model_validator(mode="after")
    def _shape(self) -> Self:
        if self.basis == "challenge" and (
            self.amount is None or self.helpers or self.defeated or self.excluded
        ):
            raise ValueError(
                "a challenge award states its amount and no helpers or defeats"
            )
        if self.basis == "creatures" and (
            self.amount is not None or not self.helpers or not self.defeated
        ):
            raise ValueError(
                "an encounter reward names its defeats and helpers and no amount"
            )
        return self


class HeroicInspirationAwardProposal(BaseModel):
    """The GameMaster gives the Sojourner's character Heroic Inspiration
    (CRD Issue 15d, ``playing-the-game.md``:423). The occasion is the
    GameMaster's; ``reason`` is private, kept with the record. It names no
    recipient: the story's one character receives it."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    reason: str = Field(min_length=1, max_length=400)


class CompanionItem(BaseModel):
    """One starting holding of a classed companion (#231 M2, A-45): an item
    record of the story's bound Rules Package, checked against it when
    created. Where the binding types the sheet's starting equipment, the
    holdings must be exactly what ``starting_equipment`` gives
    (``pipeline.rpg.starting_equipment``); under C27 (prose) they are not
    judged as starting equipment."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    record_key: str = Field(min_length=1, max_length=200)
    component_key: str | None = Field(default=None, min_length=1, max_length=200)
    quantity: StrictInt = Field(default=1, ge=1, le=999)
    equipped: bool = False


class CompanionBindProposal(BaseModel):
    """The GameMaster binds a classed companion (#231 M2, OD-M2-1; proposed
    ADR-015c amendment M-1): a new character with its own sheet, run by the
    GameMaster, never by the Sojourner. ``sheet`` is the complete character
    document, validated exactly as setup validates the hero's; ``picks``
    are the option keys of any choice its sources leave open (the GameMaster
    makes every one; a refusal lists them). ``zero_hit_point_treatment`` is
    the GameMaster's for this individual (``playing-the-game.md``:1215), with
    no default: ``character`` (death saves; recommended) or ``monster``.
    ``holdings`` are its starting items, stated even when there are none.
    Only in a Turn that proposes no roll."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str = Field(min_length=1, max_length=80)
    sheet: dict[str, Any]
    picks: tuple[str, ...] = ()
    zero_hit_point_treatment: Literal["character", "monster"]
    holdings: tuple[CompanionItem, ...]
    reason: str = Field(min_length=1, max_length=400)
    #: The GameMaster's starting-equipment choice for it (options per source,
    #: purchases, equipped), required where the binding types it (#231 M2).
    starting_equipment: dict[str, Any] | None = None
    #: The GameMaster's grants beyond it, each with its reason (#231 M2);
    #: the recipient is stamped by code in the ``bound`` event.
    gamemaster_grants: list[dict[str, Any]] | None = None


class CompanionReleaseProposal(BaseModel):
    """The GameMaster ends a classed companion's registration (#231 M2): it
    leaves the party; its sheet and history are kept. Only in a Turn that
    proposes no roll, and never while it is in a tracked encounter."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    subject: SubjectRef
    reason: str = Field(min_length=1, max_length=400)


class CompanionResumeProposal(BaseModel):
    """The GameMaster returns a released classed companion to the party by
    its exact sheet id in this story (#231 M2): the same sheet, XP, holdings,
    zero-HP treatment and history. Nothing is created or granted, and no
    name is matched. Only in a Turn that proposes no roll."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    subject: SubjectRef
    reason: str = Field(min_length=1, max_length=400)


class CompanionAdvanceProposal(BaseModel):
    """The GameMaster gains an open classed companion its next level (#231
    M2, K-10): validated as the hero's level is, on the companion's own
    sheet. ``hit_points`` is the class's fixed value or its Hit Point Die,
    rolled by the engine only after validation. Every choice the level
    offers is the GameMaster's, by the keys offered; a hidden-roll
    preference is the Sojourner's and has no field here. Only in a Turn that
    proposes no roll.

    ``picks`` makes, with the level, the choices the hero's sheet would ask
    afterwards (a level 4 feat or Ability Score Improvement and its
    increase, a further Weapon Mastery kind, Deft Explorer's Expertise), by
    the option keys a refusal lists: a companion has no sheet route, so a
    level that would leave one open is refused.

    ``completion`` true gains no level (no class, Hit Points or level
    field): ``picks`` complete what the companion's stored sheet still
    leaves open (a base Armor Class never chosen at its bind, a class
    language its binding now types), by the keys the scene's
    ``sheet_completion`` lists, on the sheet as it stands."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    subject: SubjectRef
    completion: bool = False
    class_record_key: str | None = Field(default=None, min_length=1)
    hit_points: Literal["fixed", "rolled"] | None = None
    weapon_mastery: tuple[str, ...] = ()
    picks: tuple[str, ...] = ()
    subclass: str | None = None
    primal_knowledge: str | None = None
    relinquish: str | None = None
    replacement: str | None = None
    chain: tuple[str, ...] = ()
    specialize: str | None = None
    domain: str | None = None
    forgo: bool = False
    fighting_style: str | None = None
    reason: str = Field(min_length=1, max_length=400)

    @model_validator(mode="after")
    def _level_or_completion(self) -> CompanionAdvanceProposal:
        level = (self.class_record_key, self.hit_points)
        if not self.completion:
            if None in level:
                raise ValueError("a level names class_record_key and hit_points")
            return self
        leveled = (
            *level,
            self.subclass,
            self.primal_knowledge,
            self.relinquish,
            self.replacement,
            self.specialize,
            self.domain,
            self.fighting_style,
        )
        if any(v is not None for v in leveled) or (
            self.weapon_mastery or self.chain or self.forgo
        ):
            raise ValueError("a completion gains no level: it takes only picks")
        if not self.picks:
            raise ValueError("a completion names what it completes in picks")
        return self


class AdjudicationProposalOutput(BaseModel):
    """Structured output from the RPG_ADJUDICATION model pass.

    This is the tool-use / structured-output target.  The adapter resolves
    each ``RollProposal`` into a ``ResolvedAdjudicationRecord``; the model's
    output is advisory only.
    """

    model_config = ConfigDict(extra="forbid")

    rolls: list[RollProposal]
    reasoning_note: str | None = None
    #: CRD Issue 15d: Experience Points the GameMaster awards this Turn. Only
    #: in a Turn that proposes no roll.
    experience_award: ExperienceAwardProposal | None = None
    #: CRD Issue 15d: Heroic Inspiration the GameMaster gives this Turn. Only
    #: in a Turn that proposes no roll.
    heroic_inspiration_award: HeroicInspirationAwardProposal | None = None
    #: #231 M2 (OD-M2-1): a classed companion the GameMaster binds or
    #: releases, or a released one it returns by sheet id, this Turn. Only in
    #: a Turn that proposes no roll; at most one of the three.
    companion_bind: CompanionBindProposal | None = None
    companion_release: CompanionReleaseProposal | None = None
    companion_resume: CompanionResumeProposal | None = None
    #: #231 M2 (K-10): an open companion's next level, the GameMaster's. Only
    #: in a Turn that proposes no roll; not with a bind, release or resume.
    companion_advance: CompanionAdvanceProposal | None = None
    #: CRD Issue 15d (#231, Owner ruling): the acting character's Primal
    #: Knowledge specialty matches what the Turn asks, so the character already
    #: knows it, and understands what any check this Turn conveys about it,
    #: to the depth the subject's narrowness gives. Beside a roll or not; it
    #: changes no roll.
    specialty_recall: Literal["broad", "focused", "narrow"] | None = None


# ---------------------------------------------------------------------------
# Dice service result
# ---------------------------------------------------------------------------


class DiceResult(BaseModel):
    """Immutable result from a single ``DiceService.roll`` call.

    ``raw_rolls`` contains all individual die values.  ``chosen`` is the
    single value after keep-highest or keep-lowest selection (for advantage /
    disadvantage); for a straight roll it equals ``raw_rolls[0]``.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    expression: str
    raw_rolls: tuple[int, ...]
    chosen: int
    #: Added to the roll's total by a post-roll Reaction (#231 M1, Burst of
    #: Ingenuity), never a die face: ``chosen`` and natural outcomes keep the
    #: die. Never serialized: the ledger stores the die; the decision event
    #: that added it is replayed to add it again.
    bonus: int = Field(default=0, exclude=True)


# ---------------------------------------------------------------------------
# Sheet effect (code-derived mechanical mutation)
# ---------------------------------------------------------------------------


class SheetEffect(BaseModel):
    """A single authoritative mechanical mutation to apply to the character sheet.

    Sheet effects are derived by code from ``ResolvedAdjudicationRecord`` via
    the d20 adapter — never from model output.

    Operations:
    - ``delta`` — add ``value_json`` (integer, may be negative) to ``target``
    - ``set`` — set ``target`` to the literal value in ``value_json``
    - ``apply_condition`` — add a condition to the sheet-owned condition list;
      ``value_json`` is a JSON object with condition metadata
    - ``clear_condition`` — remove matching condition from the sheet-owned list;
      ``value_json`` is a JSON object with the condition identifier to remove
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    target: str
    operation: Literal[
        "delta",
        "set",
        "apply_condition",
        "clear_condition",
        "apply_effect",
        "end_effect",
    ]
    value_json: str
    schema_version: Literal[1] = 1
    #: CRD Issue 15c: the subject the effect applies to. ``None`` is the
    #: turn's acting character (the earlier single-subject meaning).
    subject_kind: Literal["character", "creature"] | None = None
    subject_id: UUID | None = None


# ---------------------------------------------------------------------------
# Resolved adjudication record (INTERNAL — full mechanical/audit payload)
# ---------------------------------------------------------------------------


class TurnUseRef(BaseModel):
    """One action instance or once-per-turn slot a record spent, by whom
    (CRD Issue 15c, :mod:`afterworlds.pipeline.rpg.economy`)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    by: SubjectRef
    key: str = Field(min_length=1)


class CreatedCreature(BaseModel):
    """A creature a record brings into play (CRD Issue 15d: a severed Troll
    Limb), created in the delivered Turn's transaction under the id code
    minted. ``creator`` is the creature it came from; in a tracked fight it
    takes its turn immediately after its creator's. ``binding_json`` is the
    creator's exact binding, which the new instance must share;
    ``state_json`` its whole initial state."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    subject: SubjectRef
    name: str = Field(min_length=1, max_length=120)
    creator: SubjectRef
    story_id: UUID
    binding_json: str
    state_json: str


class TurnEdge(BaseModel):
    """One explicit actor-turn edge (CRD Issue 15c, contract G1)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Literal["begin", "end"]
    subject: SubjectRef


class InitiativePlace(BaseModel):
    """One place in a recorded Initiative order: the combatant and its
    total."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    subject: SubjectRef
    total: int


class SunlightFound(BaseModel):
    """One combatant's sunlight finding as an entry settled it: the
    GameMaster's determination, or the coin's when that was ambiguous."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    subject: SubjectRef
    in_sunlight: bool
    decided: Literal["gamemaster", "coin"]
    basis: str


class EncounterEvent(BaseModel):
    """An encounter event a record applies (issue #211 M2, ADR-015b 15b-48):
    combat starting in a recorded order, ending, a combatant leaving the
    order, or combatants joining it (CRD Issue 15d; ``order`` is then the
    whole order afterwards). Replayed and committed with the record's Turn,
    like edges."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Literal["start", "end", "leave", "join"]
    encounter_id: UUID | None = None
    order: tuple[InitiativePlace, ...] = ()
    subject: SubjectRef | None = None
    #: The sunlight findings a start or a join settled (CRD Issue 15d).
    sunlight: tuple[SunlightFound, ...] = ()

    @model_validator(mode="after")
    def _shape(self) -> Self:
        if self.sunlight and self.kind not in ("start", "join"):
            raise ValueError("only a start or a join settles sunlight")
        if (self.kind == "start") != (self.encounter_id is not None):
            raise ValueError("only a start carries the new encounter's id")
        if (self.kind in ("start", "join")) != bool(self.order):
            raise ValueError("only a start or a join carries the Initiative order")
        if (self.kind == "leave") != (self.subject is not None):
            raise ValueError("only a leave names a combatant")
        return self


class ReactionRef(BaseModel):
    """A Reaction decision a record carries (issue #211 M2b, ADR-015b 15b-42
    and 15b-44): the code-checked trigger, its reactor, and whether the
    GameMaster took it (an Opportunity Attack) or declined it. A taken one is
    replayed and committed with the record's Turn as a ``reaction`` event,
    spent until the start of the reactor's next turn."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    trigger_id: str = Field(min_length=1)
    reactor: SubjectRef
    taken: bool
    #: Issue #211 M2b3c2: for the Sojourner's own Opportunity Attack on a
    #: GameMaster creature's move, whether that move goes on past the
    #: interruption point (a miss, a declined attack, or a hit that only took
    #: Hit Points when the GameMaster chose ``keep_going``). ``None`` for any
    #: other Reaction.
    move_goes_on: bool | None = None
    #: Issue #211 M2c: for a GameMaster creature's readied door shut on the
    #: Sojourner's move, whether the door stands across the rest of their
    #: route, which changes the move as a hit would. ``None`` otherwise.
    bars_route: bool | None = None


class CreatureMoveRef(BaseModel):
    """A GameMaster creature's move a record carries (issue #211 M2b3c1): the
    squares it travelled and the movement it spent in its encounter turn,
    replayed and committed with the Turn as a ``move`` event. A move stopped
    at once by a party token it didn't know of travels its own square only."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    mover: SubjectRef
    token_id: str = Field(min_length=1)
    travelled: tuple[str, ...] = Field(min_length=1)
    #: Set when a party token the creature didn't know of stopped it.
    stopped_by: str | None = None
    #: The party tokens the GameMaster said it perceived, and so planned
    #: around (ADR-015b 15b-51): the knowledge its route was judged on.
    aware_of: tuple[str, ...] = ()
    movement_spent_ft: int = Field(ge=0)
    distance_ft: int = Field(ge=0)
    dash: bool = False
    disengage: bool = False
    #: Issue #211 M2b3c2: set when the route left the reach of the
    #: Sojourner's own character, who was asked about an Opportunity Attack
    #: (or, M2c, entered the squares of their Ready): the code-checked
    #: trigger the move paused at (its interruption point is where this
    #: record's ``travelled`` ends), and the squares of the route from there
    #: on. The rest is intent (ADR-015b 15b-41), walked again against the
    #: map as it then stands if the move goes on.
    paused_by: str | None = None
    ahead: tuple[str, ...] = ()
    #: The doors the move opened before its interruption point: a move opens
    #: one door free, so its rest may open another only if this is 0.
    doors_opened: int = Field(default=0, ge=0)
    #: Issue #211 M2c3: the printed entry whose committed movement this is
    #: (``CreatureMoveSelection.entry``), and the tokens whose spaces it
    #: entered, in order. A committed entry grants its own movement, so it
    #: counts nothing against the creature's movement in its turn.
    entry: str | None = None
    entered: tuple[str, ...] = ()

    @property
    def turn_movement_ft(self) -> int:
        """The movement this counts against the creature's turn."""
        return 0 if self.entry is not None else self.movement_spent_ft


class ContestParticipantResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    subject: SubjectRef
    step_id: UUID
    total: int


class ContestResolution(BaseModel):
    """The combined result of a generic contest (Group 17), computed once by
    code when the second total is accepted. Higher total wins; equal totals
    are a tie that preserves the prior situation (no winner, no effect)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1] = 1
    contest_id: UUID
    participants: tuple[ContestParticipantResult, ContestParticipantResult]
    result: Literal["win", "tie"]
    winner: SubjectRef | None
    certificate: dict[str, str]

    @model_validator(mode="after")
    def _winner_matches(self) -> Self:
        a, b = self.participants
        if a.total == b.total:
            if self.result != "tie" or self.winner is not None:
                raise ValueError("equal totals are a tie with no winner")
        else:
            best = a if a.total > b.total else b
            if self.result != "win" or self.winner != best.subject:
                raise ValueError("the higher total wins")
        return self


class ResolvedAdjudicationRecord(BaseModel):
    """Internal authoritative record of a resolved RPG roll.

    NEVER exposed to the Writer or the Sojourner directly.  Feeds
    ``rpg_roll_audit`` rows and ``sheet_effects`` only.

    ``gm_cheating_at_roll`` is a snapshot of the session config at resolution
    time; it is immutable once set.  When ``gm_cheating_at_roll=False`` (i.e.
    ``gm_cheating = off``), this record is the absolute source of truth for
    outcome and sheet mutations — Writer prose cannot override it.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    check_label: str
    visibility: RollVisibility
    expression: str
    raw_rolls: tuple[int, ...]
    modifiers_json: str
    total: int
    dc: int | None = None
    outcome: Literal[
        "success", "failure", "critical_success", "critical_failure", "undetermined"
    ]
    sheet_effects: tuple[SheetEffect, ...]
    source: Literal["ai", "hidden", "player"]
    gm_cheating_at_roll: bool
    #: The actor-turn edge this record applies, if any (CRD Issue 15c). The
    #: orchestrator replays every record's edge onto the coordination the
    #: turn read and commits it with the Turn.
    turn_edge: TurnEdge | None = None
    #: A once-per-turn use this record takes (``record/component``) for the
    #: acting character in the active turn; replayed and committed like edges.
    turn_uses: tuple[TurnUseRef, ...] = ()
    #: A contest's combined result (ADR-015b Group 17), on its record.
    contest_resolution: ContestResolution | None = None
    #: The encounter event this record applies, if any (issue #211 M2).
    encounter_event: EncounterEvent | None = None
    #: The story-placed map tokens this record's combatants are (CRD Issue
    #: 15d), bound on the map with the Turn the entry is delivered in.
    tokens_bound: tuple[TokenBinding, ...] = ()
    #: The Reaction decision this record is, if any (issue #211 M2b).
    reaction: ReactionRef | None = None
    #: The GameMaster creature's move this record is, if any (issue #211
    #: M2b3c1).
    creature_move: CreatureMoveRef | None = None
    #: The Ready the acting character readies with this record (issue #211
    #: M2c); replayed and committed with the Turn as a ``ready`` event.
    readied: ReadySelection | None = None
    #: The door a taken readied response shut (issue #211 M2c), staged on the
    #: map with the Turn the response resolves in.
    door_closed: str | None = None
    #: The active combatant whose attack this is, when it had travelled a
    #: route this turn (issue #211 M2c3): the attack ends it, so a later
    #: charge reads only the route after it. Replayed and committed with
    #: the Turn as an ``attacked`` event.
    route_spent: SubjectRef | None = None
    #: The sunlight findings this roll's own determination settled (CRD Issue
    #: 15d): a later save or contest check, never an entry (whose findings
    #: are on its ``encounter_event``). In a tracked fight they replace the
    #: encounter's findings, replayed and committed with the Turn as a
    #: ``sunlight`` event.
    sunlight: tuple[SunlightFound, ...] = ()
    #: Creatures this record brings into play (CRD Issue 15d: an end of turn
    #: severing a Troll Limb), created with the Turn and, in a tracked fight,
    #: placed after their creator as ``placed_after`` events.
    created: tuple[CreatedCreature, ...] = ()
    #: Holders whose Reaction a post-roll choice in this record took (#231
    #: M1, :mod:`afterworlds.pipeline.rpg.reaction_choices`). In a tracked
    #: fight, replayed and committed with the Turn as ``reaction`` events.
    reactions_taken: tuple[SubjectRef, ...] = ()
    #: Of this record's Reaction takers (``reaction``'s reactor and
    #: ``reactions_taken``) and its ``readied`` holder, those whose certified
    #: template typed one Reaction on every turn of combat when it resolved
    #: (#231 M1, C27 Reactive): committed with ``every_turn=True``.
    reactions_every_turn: tuple[SubjectRef, ...] = ()
    #: #231 M2 (ADR-015b 15b-56): on an ``end_turn`` record, the sizes the
    #: GameMaster determined for the end (its proposal's), remembered on the
    #: story's coordination with the Turn as a ``size`` event.
    bystander_sizes: tuple[BystanderSize, ...] = ()


# ---------------------------------------------------------------------------
# Writer-facing adjudication view (visibility-filtered)
# ---------------------------------------------------------------------------


class WriterAdjudicationView(BaseModel):
    """Visibility-filtered view of a resolved roll, passed to the Writer.

    For HIDDEN rolls: ``total``, ``dc``, and ``outcome`` are None.
    The Writer receives only what the character perceives.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    check_label: str
    visibility: RollVisibility
    player_facing_summary: str
    total: int | None = None
    dc: int | None = None
    outcome: (
        Literal[
            "success", "failure", "critical_success", "critical_failure", "undetermined"
        ]
        | None
    ) = None


# ---------------------------------------------------------------------------
# Pending roll request (player-roll announce / consume lifecycle)
# ---------------------------------------------------------------------------


class PendingRollRequest(BaseModel):
    """A persisted player-roll request, one step of an action-resolution
    sequence (CRD Issue 15b).

    Revised per ADR-015b's Column Disposition and Owner Decision 15b-36: the
    eight legacy display/derivation fields are gone; the structured
    ``instruction_snapshot_json`` is the only instruction authority, and
    display text derives from it. ``schema_version`` is a diagnostic marker
    (2 when a structured instruction is linked); ``instruction_id is None``
    is the signal code checks. ``adapter_context_hash`` is a non-authoritative
    internal drift diagnostic.
    """

    model_config = ConfigDict(extra="forbid")

    request_id: UUID
    story_id: UUID
    session_id: UUID
    character_id: UUID
    visibility: RollVisibility
    source_proposal_ref: str
    originating_turn_id: UUID
    consumed_turn_id: UUID | None = None
    status: Literal["pending", "consumed", "cancelled", "expired"] = "pending"
    created_at: datetime
    schema_version: Literal[1, 2] = 2
    adapter_context_hash: str | None = None
    sequence_id: UUID | None = None
    step_id: UUID | None = None
    instruction_id: UUID | None = None
    instruction_revision: int | None = None
    instruction_schema_version: int | None = None
    instruction_snapshot_json: str | None = None


# ---------------------------------------------------------------------------
# Roll instruction contract (CRD Issue 15b, ADR-015b Group 2)
# ---------------------------------------------------------------------------

_Outcome = Literal[
    "success", "failure", "critical_success", "critical_failure", "undetermined"
]

#: The roll purposes whose instruction compares a total against a target.
_MAX_DICE = 100
_MAX_SIDES = 1000


class RollTerm(BaseModel):
    """One independently meaningful dice term (15b-4, 15b-5).

    Bounded positive ``count``/``sides``; ``keep_count`` only for a keep
    rule, then ``1 <= keep_count <= count``. No formula is executed.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1] = 1
    term_id: UUID
    count: int = Field(gt=0, le=_MAX_DICE)
    sides: int = Field(gt=1, le=_MAX_SIDES)
    selection_rule: DiceSelectionRule
    keep_count: int | None = None
    contribution: RollContribution = RollContribution.ADD
    label: str | None = None

    @model_validator(mode="after")
    def _keep_count_matches_rule(self) -> Self:
        if self.selection_rule is DiceSelectionRule.SUM_ALL:
            if self.keep_count is not None:
                raise ValueError("keep_count is only for keep-highest/keep-lowest")
        elif self.keep_count is None or not 1 <= self.keep_count <= self.count:
            raise ValueError(
                f"keep_count must be between 1 and count ({self.count}), "
                f"got {self.keep_count}"
            )
        return self


class RollModifierComponent(BaseModel):
    """One code-owned integer modifier of an instruction. A ``HIDDEN``
    component never reaches a player view, nor does its existence."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1] = 1
    modifier_id: UUID
    label: str
    value: int
    visibility: ModifierVisibility
    source_kind: str
    source_reference: str | None = None


class RollAdjustmentOption(BaseModel):
    """A parameterless, backend-derived adjustment of a pending roll (15b-9,
    15b-10). ``ability_id`` (the feature or rule granting it) is backend-only."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1] = 1
    option_id: str
    ability_id: str
    timing: RollAdjustmentTiming
    player_visible_label: str
    resource_preview: str | None = None


class NaturalOutcome(BaseModel):
    """A die face whose outcome the rules fix whatever the total (an attack's
    natural 20 or 1; a death save's). Backend-only."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    face: int
    outcome: _Outcome


class ContestLinkage(BaseModel):
    """Backend-only contest linkage on a participant's instruction (ADR-015b
    Group 17): the contest, both participants and the supplement
    certificate. ``counterpart_perceived`` is the GameMaster-selected fact
    that the acting character perceives the opposition."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    contest_id: UUID
    participant: SubjectRef
    counterpart: SubjectRef
    counterpart_perceived: bool
    certificate: dict[str, str]
    #: On the first participant's instruction: the counterpart's instruction,
    #: frozen when the contest is created (stored-snapshot authority); its
    #: dice are drawn only when the first result is accepted.
    counterpart_instruction: RollInstructionSnapshot | None = None


class RerollLink(BaseModel):
    """Backend-only: the earlier die of its operation this one rerolls
    (ADR-015b Group 3 post-roll amendment, CRD Issue 15d). The pool keeps
    every die as rolled; the die at ``position`` of the pool first rolled at
    ``rerolls_step_id`` is replaced by this one, in event order."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    rerolls_step_id: UUID
    position: int = Field(ge=0)
    ability_id: str


class RollInstructionSnapshot(BaseModel):
    """The authoritative structured roll instruction (15b-3).

    ``display_expression``/``display_label`` are display text only. ``dc`` is
    the code-verified target, ``None`` when nothing is compared. The fields
    after ``step_id`` are backend-only and never enter a player view: who
    rolls, the operation and die it belongs to in its sequence, natural-face
    outcomes, an automatic Critical Hit on success, and contest linkage.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1] = 1
    instruction_id: UUID
    instruction_revision: int = Field(ge=1)
    purpose: RollPurpose
    terms: tuple[RollTerm, ...] = Field(min_length=1)
    modifier_components: tuple[RollModifierComponent, ...]
    display_expression: str
    display_label: str
    dc: int | None = None
    source_rule_refs: tuple[str, ...]
    adjustment_options: tuple[RollAdjustmentOption, ...] = ()
    sequence_id: UUID
    step_id: UUID
    roller: SubjectRef
    operation_index: int = Field(ge=0)
    die_index: int = Field(ge=0)
    natural_outcomes: tuple[NaturalOutcome, ...] = ()
    critical_on_success: bool = False
    contest: ContestLinkage | None = None
    #: A post-roll reroll's die: what it replaces (``None`` otherwise).
    reroll: RerollLink | None = None
    #: Each die's own face is counted (Great Weapon Fighting), so a total of
    #: several dice cannot be accepted in place of their faces.
    faces_counted: bool = False

    @model_validator(mode="after")
    def _distinct_ids(self) -> Self:
        terms = [t.term_id for t in self.terms]
        if len(set(terms)) != len(terms):
            raise ValueError("term_id values are unique within an instruction")
        options = [o.option_id for o in self.adjustment_options]
        if len(set(options)) != len(options):
            raise ValueError("adjustment option ids are unique")
        return self


class PlayerRollTermView(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1] = 1
    term_id: UUID
    count: int
    sides: int
    selection_rule: DiceSelectionRule
    keep_count: int | None = None
    contribution: RollContribution
    label: str | None = None


class PlayerModifierView(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1] = 1
    modifier_id: UUID
    label: str
    value: int


class PlayerAdjustmentOptionView(BaseModel):
    """``ability_id`` is deliberately absent: it is backend-only."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1] = 1
    option_id: str
    player_visible_label: str
    resource_preview: str | None = None


class SequenceProgressView(BaseModel):
    """``step_index`` is 1-based and counts the player's own interactions
    only; ``known_step_count`` is ``None`` when later steps depend on
    unresolved outcomes."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1] = 1
    step_index: int = Field(ge=1)
    known_step_count: int | None = None
    step_label: str | None = None
    sequence_label: str | None = None


class PlayerRollInstructionView(BaseModel):
    """The player-visible projection of a pending roll (15b-17)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1] = 1
    pending_roll_request_id: UUID
    sequence_id: UUID
    instruction_id: UUID
    instruction_revision: int
    purpose: RollPurpose
    interaction_phase: Literal[RpgInteractionPhase.PENDING_ROLL]
    progress: SequenceProgressView
    display_label: str
    display_expression: str
    terms: tuple[PlayerRollTermView, ...]
    visible_modifiers: tuple[PlayerModifierView, ...]
    visible_modifier_total: int
    adjustment_options: tuple[PlayerAdjustmentOptionView, ...]
    #: What the roller may do once the dice show (Heroic Inspiration, Luck):
    #: announced only; the choice itself is the decision that follows the
    #: roll (ADR-015b Group 3 amendment). Never an adjustment to apply now.
    post_roll_options: tuple[PlayerAdjustmentOptionView, ...] = ()
    #: Each die's face must be reported (no aggregate total): a post-roll
    #: option of a pool of more than one die chooses among its faces.
    raw_values_required: bool = False


# ---------------------------------------------------------------------------
# Mechanical decision contract (ADR-015b Group 16, 15b-35)
# ---------------------------------------------------------------------------


class PlayerRoute(BaseModel):
    """One way the Sojourner may have meant, drawn when the map pops up for a
    route choice (issue #211, ADR-015b 15b-47). Built from the player view
    only: a square over an unspotted pit is just a square."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1] = 1
    letter: str
    #: Player-visible words for the way ("by the mill door").
    summary: str
    #: The gridded squares walked, the mover's own first, as labels ("B5").
    squares: tuple[str, ...]
    #: The way the route crosses into the area, and the area, by label.
    via_label: str
    area_label: str
    #: The map revision the route was drawn on.
    map_revision: int = Field(ge=0)


class MechanicalDecisionOptionSnapshot(BaseModel):
    """``source_rule_ref`` and ``provisional_effects_json`` are backend-only."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1] = 1
    option_id: str
    player_visible_label: str
    source_rule_ref: str | None = None
    provisional_effects_json: str
    #: A route choice's way (issue #211, 15b-47); player-safe by construction.
    route: PlayerRoute | None = None


class MechanicalDecisionSnapshot(BaseModel):
    """The stored authority of a pending decision. Validation and the
    event/audit reconstruction read only this, never live state."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1] = 1
    decision_id: UUID
    decision_revision: int = Field(ge=1)
    prompt: str
    options: tuple[MechanicalDecisionOptionSnapshot, ...] = Field(min_length=1)
    source_rule_refs: tuple[str, ...]
    sequence_id: UUID
    step_id: UUID
    #: Whose choice it is (ADR-015b 15b-39): the Sojourner's (offered as a
    #: pending interaction) or the GameMaster's (asked in the same
    #: adjudication, 15b-44; never offered).
    chooser: Literal["sojourner", "gamemaster"] = "sojourner"

    @model_validator(mode="after")
    def _distinct_options(self) -> Self:
        ids = [o.option_id for o in self.options]
        if len(set(ids)) != len(ids):
            raise ValueError("option_id values are unique within a decision")
        return self


class MechanicalDecisionOption(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1] = 1
    option_id: str
    player_visible_label: str
    route: PlayerRoute | None = None


class PendingMechanicalDecisionView(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1] = 1
    decision_request_id: UUID
    sequence_id: UUID
    decision_revision: int
    interaction_phase: Literal[RpgInteractionPhase.PENDING_MECHANICAL_DECISION]
    prompt: str
    options: tuple[MechanicalDecisionOption, ...]


class MechanicalDecisionSubmission(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1] = 1
    decision_request_id: UUID
    expected_decision_revision: StrictInt
    option_id: str


class ActionResolutionAdvanceResult(BaseModel):
    """Exactly the payload matching ``interaction_phase``; neither when ready."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1] = 1
    sequence_id: UUID
    interaction_phase: RpgInteractionPhase
    pending_roll: PlayerRollInstructionView | None = None
    pending_decision: PendingMechanicalDecisionView | None = None

    @model_validator(mode="after")
    def _one_payload(self) -> Self:
        expected = (
            self.interaction_phase is RpgInteractionPhase.PENDING_ROLL,
            self.interaction_phase is RpgInteractionPhase.PENDING_MECHANICAL_DECISION,
        )
        actual = (self.pending_roll is not None, self.pending_decision is not None)
        if expected != actual:
            raise ValueError("the payload must match interaction_phase")
        return self


# ---------------------------------------------------------------------------
# Player-roll submissions (15b-14, 15b-15)
# ---------------------------------------------------------------------------


class PlayerRollTermResult(BaseModel):
    """Raw die faces as submitted. Exact integers only (``StrictInt``): a
    string, float or boolean is refused at ingress, never coerced into a
    legal face (#127 Validation 5, AC16)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1] = 1
    term_id: UUID
    values: tuple[StrictInt, ...]


class RawPlayerRollSubmission(BaseModel):
    """Raw values grouped by ``term_id``. No formula, modifier, target,
    outcome or total is submitted; the backend derives them."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1] = 1
    source: Literal["inline_ui", "physical_self_report"]
    pending_roll_request_id: UUID
    expected_instruction_revision: StrictInt
    term_results: tuple[PlayerRollTermResult, ...]


class PhysicalAggregateRollSubmission(BaseModel):
    """A physical report of the total only: the player's dice plus the
    visible modifiers they were shown. No raw die is ever fabricated."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1] = 1
    source: Literal["physical_self_report"]
    pending_roll_request_id: UUID
    expected_instruction_revision: StrictInt
    reported_aggregate: StrictInt


RollSubmission = Annotated[
    RawPlayerRollSubmission | PhysicalAggregateRollSubmission,
    Field(union_mode="left_to_right"),
]


# ---------------------------------------------------------------------------
# Resolved steps and the ready bundle
# ---------------------------------------------------------------------------


class DerivedRollTermResult(BaseModel):
    """``selected_indices`` are zero-based indexes into ``values``: every one
    for ``SUM_ALL``, the kept dice for a keep rule, so kept and omitted dice
    stay reconstructable."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1] = 1
    term_id: UUID
    values: tuple[int, ...]
    selected_indices: tuple[int, ...]
    contribution_applied_subtotal: int


class ResolvedSequenceStep(BaseModel):
    """One accepted step. The sequence's provisional working view only; the
    durable provenance is the event ledger (15b-34)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1] = 1
    sequence_id: UUID
    step_id: UUID
    step_index: int = Field(ge=1)
    kind: ResolvedStepKind
    instruction_snapshot: RollInstructionSnapshot | None = None
    submission_source: RollSubmissionSource | None = None
    submitted_term_results: tuple[PlayerRollTermResult, ...] | None = None
    reported_aggregate: int | None = None
    raw_values_complete: bool | None = None
    derived_term_results: tuple[DerivedRollTermResult, ...] = ()
    authoritative_total: int | None = None
    internal_outcome: _Outcome | None = None
    decision_snapshot: MechanicalDecisionSnapshot | None = None
    accepted_option_id: str | None = None
    writer_view: WriterAdjudicationView | None = None
    provisional_effects: tuple[SheetEffect, ...] = ()


class ReadyActionResolutionBundle(BaseModel):
    """The complete internal bundle of a ready sequence. The orchestrator
    passes only the visibility-filtered ``writer_views`` to the Writer."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1] = 1
    sequence_id: UUID
    story_id: UUID
    session_id: UUID
    node_id: UUID
    character_id: UUID
    originating_turn_id: UUID
    originating_user_input: str
    resolved_steps: tuple[ResolvedSequenceStep, ...]
    writer_views: tuple[WriterAdjudicationView, ...]
    accumulated_provisional_effects: tuple[SheetEffect, ...]


class ActionResolutionSequence(BaseModel):
    """A persisted sequence: one declared action or linked action group.

    At most one unresolved sequence per story (partial unique index); at most
    one pending interaction."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1] = 1
    sequence_id: UUID
    story_id: UUID
    session_id: UUID
    node_id: UUID
    character_id: UUID
    originating_turn_id: UUID
    status: ActionResolutionStatus
    current_interaction_kind: SequenceInteractionKind
    current_pending_roll_request_id: UUID | None = None
    current_decision_request_id: UUID | None = None
    resolved_steps: tuple[ResolvedSequenceStep, ...]
    projected_state_json: str
    provisional_effects_json: str
    created_at: datetime
    updated_at: datetime

    @model_validator(mode="after")
    def _one_interaction(self) -> Self:
        if (
            self.current_pending_roll_request_id is not None
            and self.current_decision_request_id is not None
        ):
            raise ValueError("a sequence exposes one pending interaction at most")
        return self


# ---------------------------------------------------------------------------
# Action-resolution event ledger (ADR-015b Group 15, 15b-34)
# ---------------------------------------------------------------------------


class RollEventPayload(BaseModel):
    """A ``PLAYER_ROLL``/``AI_ROLL``/``HIDDEN_ROLL`` event. ``total`` and
    ``outcome`` are never null; only the snapshot's ``dc`` may be.
    ``pending_roll_request_id`` is set exactly for player rolls.
    ``contest_resolution`` is set only on a contest-completing roll."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1] = 1
    kind: Literal[
        ResolvedStepKind.PLAYER_ROLL,
        ResolvedStepKind.AI_ROLL,
        ResolvedStepKind.HIDDEN_ROLL,
    ]
    instruction_snapshot: RollInstructionSnapshot
    submission_source: RollSubmissionSource
    pending_roll_request_id: UUID | None
    raw_input_json: str | None
    aggregate_input_json: str | None
    derived_selections_json: str
    subtotal: int | None
    total: int
    outcome: _Outcome
    gm_cheating_at_roll: bool
    contest_resolution: ContestResolution | None = None

    @model_validator(mode="after")
    def _source_consistency(self) -> Self:
        player = self.kind is ResolvedStepKind.PLAYER_ROLL
        backend = self.submission_source is RollSubmissionSource.BACKEND_DICE_SERVICE
        if player == backend:
            raise ValueError(
                "a player roll arrives inline or by physical report; an AI or "
                "hidden roll by the backend dice service"
            )
        if player != (self.pending_roll_request_id is not None):
            raise ValueError("pending_roll_request_id is set exactly for player rolls")
        if (self.raw_input_json is None) == (self.aggregate_input_json is None):
            raise ValueError("exactly one of raw or aggregate input is recorded")
        aggregate = self.aggregate_input_json is not None
        if aggregate and (
            self.submission_source is not RollSubmissionSource.PHYSICAL_SELF_REPORT
        ):
            # Only a physical self-report may be aggregate-only (15b-15): the
            # backend and an inline roll always know every die.
            raise ValueError("only a physical self-report records an aggregate only")
        if aggregate != (self.subtotal is None) or (
            aggregate and self.derived_selections_json != "[]"
        ):
            raise ValueError(
                "an aggregate-only report derives no selection or subtotal; raw "
                "values always do"
            )
        if self.instruction_snapshot.dc is None and self.outcome != "undetermined":
            raise ValueError("a roll with no target resolves undetermined")
        linkage = self.instruction_snapshot.contest
        reroll = self.instruction_snapshot.reroll
        resolution = self.contest_resolution
        # A reroll of the second participant's die completes the contest too
        # (Group 3 post-roll amendment); the ledger check (_carriers) places it.
        if resolution is not None and not (
            (linkage is not None and linkage.contest_id == resolution.contest_id)
            or (
                linkage is None
                and reroll is not None
                and reroll.rerolls_step_id == resolution.participants[1].step_id
            )
        ):
            raise ValueError("only a roll of that contest completes it")
        return self


class AdjustmentEventPayload(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1] = 1
    kind: Literal[ResolvedStepKind.ADJUSTMENT] = ResolvedStepKind.ADJUSTMENT
    resulting_instruction_snapshot: RollInstructionSnapshot
    accepted_adjustment_option_id: str


class MechanicalDecisionEventPayload(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1] = 1
    kind: Literal[ResolvedStepKind.MECHANICAL_DECISION] = (
        ResolvedStepKind.MECHANICAL_DECISION
    )
    decision_snapshot: MechanicalDecisionSnapshot
    accepted_decision_option_id: str
    #: Set only when keeping a contest participant's die after a post-roll
    #: question completed the contest (ADR-015b Group 3 amendment).
    contest_resolution: ContestResolution | None = None


EventPayload = Annotated[
    RollEventPayload | AdjustmentEventPayload | MechanicalDecisionEventPayload,
    Field(discriminator="kind"),
]


class ActionResolutionEvent(BaseModel):
    """One immutable, append-only accepted mechanical outcome. Its common
    envelope carries the stable story/session/character identity, so the final
    audit never joins sequence or session state."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1] = 1
    event_id: UUID
    sequence_id: UUID
    step_id: UUID
    story_id: UUID
    session_id: UUID
    character_id: UUID
    event_order: int = Field(ge=1)
    kind: ResolvedStepKind
    mechanical_provenance: str
    provisional_effects_json: str
    created_at: datetime
    payload: EventPayload

    @model_validator(mode="after")
    def _kind_matches_payload(self) -> Self:
        if self.kind is not self.payload.kind:
            raise ValueError(
                f"kind {self.kind.value} must match payload kind "
                f"{self.payload.kind.value}"
            )
        payload = self.payload
        snapshot: RollInstructionSnapshot | MechanicalDecisionSnapshot = (
            payload.instruction_snapshot
            if isinstance(payload, RollEventPayload)
            else (
                payload.resulting_instruction_snapshot
                if isinstance(payload, AdjustmentEventPayload)
                else payload.decision_snapshot
            )
        )
        if (snapshot.sequence_id, snapshot.step_id) != (
            self.sequence_id,
            self.step_id,
        ):
            raise ValueError("an event records its own sequence step's snapshot")
        return self


# ---------------------------------------------------------------------------
# RPG visible-state payload (character-visible only; hidden state excluded)
# ---------------------------------------------------------------------------


class VisibleCharacterState(BaseModel):
    """Character state visible to the Sojourner.

    ``active_conditions`` contains only ``display_label`` strings for
    conditions with ``ConditionVisibility.VISIBLE``.  Hidden conditions are
    excluded by construction.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    character_name: str
    character_class: str
    level: int
    current_hp: int
    maximum_hp: int
    active_conditions: tuple[str, ...]


class VisibleItem(BaseModel):
    """An inventory item visible to the Sojourner."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    quantity: int = 1


class VisibleLocation(BaseModel):
    """The current location as the character perceives it."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    brief_description: str | None = None


class VisibleRelationship(BaseModel):
    """A relationship the character is aware of."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    character_name: str
    relationship_description: str


class RpgVisibleState(BaseModel):
    """Visible game state for the RPG mode sidebar / visible-state surface.

    Character-visible only.  Hidden state (hidden rolls, unseen threats,
    undetected NPCs, hidden relationships) excluded by construction.
    ``schema_version`` is a payload version lock — consumers must check it.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    character: VisibleCharacterState
    inventory: tuple[VisibleItem, ...]
    location: VisibleLocation | None = None
    relationship_meters: tuple[VisibleRelationship, ...]
    known_objectives: tuple[str, ...]
    schema_version: Literal[1] = 1


ContestLinkage.model_rebuild()
RollInstructionSnapshot.model_rebuild()

__all__ = [
    "ActionResolutionAdvanceResult",
    "ActionResolutionEvent",
    "ActionResolutionSequence",
    "AdjudicationProposalOutput",
    "CompanionBindProposal",
    "CompanionItem",
    "CompanionReleaseProposal",
    "CompanionResumeProposal",
    "CompanionAdvanceProposal",
    "ExperienceAwardProposal",
    "HeroicInspirationAwardProposal",
    "AdjustmentEventPayload",
    "ContestLinkage",
    "ContestParticipant",
    "ContestSelection",
    "ContestParticipantResult",
    "ContestResolution",
    "CreatureMoveRef",
    "CreatureMoveSelection",
    "DerivedRollTermResult",
    "DiceResult",
    "EnemyNear",
    "AuraCoverage",
    "MechanicalDecisionEventPayload",
    "MechanicalDecisionOption",
    "MechanicalDecisionOptionSnapshot",
    "MechanicalDecisionSnapshot",
    "MechanicalDecisionSubmission",
    "NaturalOutcome",
    "PendingMechanicalDecisionView",
    "PendingRollRequest",
    "PhysicalAggregateRollSubmission",
    "PlayerAdjustmentOptionView",
    "PlayerModifierView",
    "PlayerRollInstructionView",
    "PlayerRollTermResult",
    "PlayerRollTermView",
    "PlayerRoute",
    "RawPlayerRollSubmission",
    "ReactionCoverage",
    "ReactionRef",
    "ReadyActionResolutionBundle",
    "ResolvedAdjudicationRecord",
    "ResolvedSequenceStep",
    "RollAdjustmentOption",
    "RollEventPayload",
    "RollInstructionSnapshot",
    "RollModifierComponent",
    "RollProposal",
    "RollSubmission",
    "RollTerm",
    "RpgVisibleState",
    "SequenceProgressView",
    "SheetEffect",
    "VisibleCharacterState",
    "VisibleItem",
    "VisibleLocation",
    "VisibleRelationship",
    "WriterAdjudicationView",
    # Re-export visibility enums for convenience
    "ConditionVisibility",
    "RollVisibility",
]
