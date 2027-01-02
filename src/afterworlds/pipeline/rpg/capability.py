"""Bounded d20 capability manifest and certification — CRD Issue 15c.

The manifest declares, per roster operation, whether this adapter executes it,
holds it on named semantic authority not yet accepted, or excludes it. Only an
``EXECUTABLE`` operation can run, and only after :func:`certify` succeeds.

Certification binds an operation to the exact authority the adapter was
certified against: the release (package, release version, mechanical
projection), the adapter and manifest versions, and a fingerprint over the
content-derived schema identity (:func:`component_schema_id`, override-aware)
of every component that governs the operation. An override that changes any
governing component, a different projection, or a missing component makes the
operation uncertified for that binding; unrelated overrides do not.

Every refusal is an :class:`AdjudicationRefusal` carrying a
:class:`RefusalKind`, so unsupported capability is distinguishable from
missing state, missing or unpublished authority, a stale binding, an
incompatible certification and an invalid selection.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID

from afterworlds.pipeline.rpg.models import AdjudicationPassError
from afterworlds.services.dnd5e_state.authority import (
    AuthorityIndex,
    component_schema_id,
)

__all__ = [
    "ADAPTER_VERSION",
    "AWARD_FINGERPRINT",
    "AWARD_RULES",
    "MANIFEST",
    "MANIFEST_VERSION",
    "AdjudicationRefusal",
    "Capability",
    "CapabilityStatus",
    "Certificate",
    "FALL_FINGERPRINTS",
    "FALL_RULES",
    "FIXED_DC_CHECKS",
    "TOOL_COMPONENTS",
    "Operation",
    "RefusalKind",
    "certify",
    "certify_award",
    "certify_fall",
    "fall_governing",
    "governing_fingerprint",
]

#: CRD Issue 15b: the contest operation is added and every operation's dice
#: may be the Sojourner's (an action-resolution sequence). No other governing
#: set or fingerprint moved.
#: Issue #211 M2b (ADR-015b 15b-42, 15b-44): a GameMaster creature's
#: Opportunity Attack on the Sojourner's move is a ``creature_attack`` that
#: takes a code-checked trigger, and ``decline_reaction`` declines one; the
#: creature attack's fingerprint moves with the Reaction procedure.
#: Issue #211 M2b3c1 (ADR-015b Group 18): ``creature_move`` walks a GameMaster
#: creature over the map on its own turn. No other governing set moved.
#: CRD Issue 15d (#231): checks a Thaumaturge or Magician bonus can change
#: refuse unless validated grants prove the alternative role; those that roll
#: certify the order feature per subject. Runtime behaviour changed under an
#: unchanged manifest and fingerprints, so only the adapter version moves.
#: CRD Issue 15d M1 C11 (#231): Find Familiar's effect, a ``creature_attack``
#: governing component, gains its created-creature turn fact, so that one
#: fingerprint moves with the authority; no governing set or adapter code
#: changed, so only the manifest version moves.
#: CRD Issue 15d (#231): checks, saves and weapon and creature attacks
#: certify, per subject (``certify_template``), the source records of the
#: proficiency and armor/Shield training grants they use and the Weapon
#: Mastery feature an attack's mastery, Cleave or Nick rests on; an override
#: of one now refuses where the roll used to proceed; and a Weapon Mastery
#: choice's Melee restriction (Barbarian) is executed in play. Runtime behaviour
#: changed under unchanged fingerprints and manifest, so only the adapter
#: version moves.
#: CRD Issue 15d (#231): the ``rage`` operation enters and extends a
#: Barbarian's Rage, and checks execute Rage's Strength Advantage and Primal
#: Knowledge's Strength option instead of holding every Barbarian's checks.
#: No existing governing set or fingerprint moved; the manifest gains one
#: operation and the adapter's behaviour changed, so both versions move.
#: CRD Issue 15d (#231, Owner ruling A): ``rage`` reads C17 revision 2's
#: uses, early end, extension and longest duration, and the GameMaster
#: attests the Rage's elapsed game time (``rage: elapsed``); the guessed
#: count of turns against the cap is removed. Runtime behaviour changed under
#: an unchanged governing set and manifest, so only the adapter version moves.
#: CRD Issue 15d (#231): a raging character's saving throws execute Rage's
#: typed Strength Advantage instead of refusing, and Rage entry requires C18's
#: typed entry restriction (``effect_entry_restriction``): entry in worn armor
#: of its category is refused before a use is spent, and a binding without
#: the fact (C17 and earlier) is refused entry on certification; no prose
#: clause is executed. With it, hidden checks apply the player's standing
#: Primal Knowledge preference. Behaviour only: the adapter version moves to
#: 15 with C18's recording integrated, the inventory regenerated and proofs
#: re-bound.
#: CRD Issue 15d (#231): the ``rest`` operation finishes a GameMaster-attested
#: Short or Long Rest, giving back typed feature uses (Rage's), ending a
#: standing Rage and, on a Long Rest, restoring Hit Points; every untyped rest
#: benefit that would change the character refuses by name. No existing
#: governing set or fingerprint moved; the manifest gains one operation and
#: the adapter's behaviour changed, so both versions move. The ``rest``
#: operation was then remade as a persistent episode (start, interrupt,
#: resume, finish, abandon), governing also each rest's ``starting`` and the
#: Long Rest's ``resuming``; unpublished, so the versions are kept.
#: CRD Issue 15d (#231) C21: ``begin_turn`` governs what a typed
#: Regeneration's regain at 0 reads (``death_saving_throws``,
#: ``falling_unconscious``); a fingerprint published under ``-12`` (on
#: ``main``) moves, so the manifest version moves. Runtime behaviour also
#: changed since ``-16`` was published on ``main`` (Danger Sense, creature
#: limited uses and rests, Undead Fortitude and Regeneration, zero-HP aura
#: refusals, subclass gain levels, withheld hidden refusals), so the adapter
#: version moves too.
#: CRD Issue 15d (#231) M1 contributors: checks, Initiative, saves, the
#: character's own attacks, damage to a character, falls and its turn start
#: refuse unexecuted contributors before any die, and check contributors whose
#: source cannot reach a check (Initiative above all) no longer refuse it.
#: Runtime behaviour changed since ``-17`` was published on ``main`` under an
#: unchanged governing set and manifest, so only the adapter version moves.
#: CRD Issue 15d (#231) M1 Initiative: ``start_encounter`` and
#: ``join_encounter`` place a creature its spell creates on its creator's
#: count, reading C11's created-creature turn on four spells' ``effect``;
#: those join their governing set, so their fingerprint, published under
#: ``-13`` (on ``main``), moves and the manifest version moves. A steed's
#: ``begin_turn`` reads Find Steed's (unridden, Owner Decision 2026-12-05 D2 a),
#: which joins its governing set too: its ``-13`` fingerprint moves as well.
#: Selecting C23 (still ``-14``, unpublished): every operation governs the
#: reroll rules and ``weapon_attack`` the Unarmed Strike and the Reaction, so
#: every fingerprint is re-pinned.
#: CRD Issue 15d (#231) M1, C24: ``-14`` and ``-18`` are on ``main``.
#: ``begin_turn`` executes Heroic Rally, whose regain turns on the
#: Bloodied predicate and stops at the Hit Point ceiling, and
#: ``weapon_attack`` Dark One's Blessing, whose Temporary Hit Points
#: don't stack: those rules join their governing sets, so both
#: fingerprints move and the manifest version moves. Runtime behaviour
#: changed too (Champion turn starts and Initiative, the Order check
#: bonus, Relentless Endurance, Slow Fall, the Ring of Feather Falling,
#: narrowed and new contributor holds), so the adapter version moves.
#: CRD Issue 15d (#231) M1 protections, still on C24: ``-15`` and ``-19``
#: are on ``main``. ``creature_attack`` and ``creature_save_effect`` now
#: grant Dark One's Blessing to a bystander holder the GameMaster names
#: within 10 feet (``enemies_within_10_feet``), whose Temporary Hit Points
#: don't stack: that rule joins both governing sets, so both fingerprints
#: move and the manifest version moves. Runtime behaviour changed too (the
#: bystander clause on all three damaging routes, a fall's damage preflight
#: and Slow Fall's encounter refusal before the fall's die), so the adapter
#: version moves. A Sojourner's fall is certified by no operation (the
#: move is the mapper's, #211): its shared reads are fact-shape checked
#: (``damage._one``, ``movement`` citations) and its features per subject.
#: CRD Issue 15d (#231) M1 playtest readiness, still on C24: ``-16`` and
#: ``-20`` are on ``main``. A Sojourner's fall stays an adapter-owned
#: consequence of the mapper's move, under no operation, but its shared
#: rules are now pinned per branch (:data:`FALL_RULES`) and certified
#: before its die (:func:`certify_fall`): the fall's own rule, the damage,
#: save and condition rules a damaging fall reads, and the Reaction Slow
#: Fall spends, now executed in a tracked encounter. The manifest gains
#: those pins and loses a stale exclusion clause, so its version moves; no
#: operation's governing set or fingerprint moved
#: (``review-15d-m1/m1-playtest-cert/``). Runtime behaviour changed too
#: (Slow Fall in an encounter; refusals before any die for a condition hit on
#: an Aura of Devotion or Courage ally, a held feature's untyped condition
#: Immunity, and Loathsome Limbs; every save contributor named), so the
#: adapter version moves.
#: CRD Issue 15d (#231) M1 award, auras and Mindless Rage, on C25:
#: ``-17`` and ``-21`` are on ``main``. The GameMaster's Heroic Inspiration
#: award is a code-owned record under no operation, like a fall: the two
#: rules it reads are pinned (:data:`AWARD_RULES`) and certified before any
#: effect (:func:`certify_award`). The manifest gains that pin, so its version
#: moves; no operation's governing set or fingerprint moved
#: (``review-15d-m1/m1-c25-cert/``). Runtime behaviour changed (the award;
#: Aura of Protection's save bonus, its ally and death-save cover; Courage's,
#: Devotion's and Mindless Rage's Immunities; Mindless Rage's end on entry),
#: each executed only where the binding types it, so the adapter version
#: moves.
#: CRD Issue 15d (#231) M1 integrated play, still on C25: ``-18`` and ``-22``
#: are on ``main``. No fact, operation, governing set, pin or exclusion moved
#: (``review-15d-m1/m1-integrated-inventory/``), so the manifest stays.
#: Runtime behaviour changed (an area save effect's per-target
#: ``aura_coverage`` and its simultaneous saves; a death save's total
#: includes Aura of Protection; the executed Immunities recorded in the audit
#: provenance; sheet Expertise legality, its repair and a check refused while
#: an Expertise choice that could double it is unmade; Protector or Warden
#: with part of its training named; Primal Champion's and Body and Mind's
#: untyped increases refused by name; the Writer's Initiative and own-damage
#: lines), so the adapter version moves.
#: CRD Issue 15d (#231) M1 damage reporting and award delivery, still on C25:
#: ``-18`` and ``-23`` are on ``main``. No fact, operation, governing set,
#: pin or exclusion moved (``review-15d-m1/m1-damage-inventory/``), so the
#: manifest stays. Runtime behaviour changed (a hit's provenance names its
#: character, its temporary Hit Points before and the roll before a save
#: halved it; the Writer's damage line is the acting character's only, with
#: the save, the response, temporary Hit Points, a drop to 0, death and a
#: failed death save named; a fall sequence after a hidden spend words the
#: Heroic Inspiration award neutrally), so the adapter version moves.
#: CRD Issue 15d (#231) M1 contributor precision and choice repair, still on
#: C25: ``-18`` and ``-24`` are on ``main``. No fact, operation, governing
#: set, pin or exclusion moved (``review-15d-m1/m1-repair-inventory/``), so
#: the manifest stays. Runtime behaviour changed (a character's weapon attack
#: hands an Orc's Relentless Endurance its damage bound; a Death Burst holder
#: under character treatment is held only where it can die, including its
#: death save; Greater Magic Resistance holds only a save the source labels
#: magical; the Order-role cantrip repair offers and checks the result; Weapon
#: Mastery choices and a feat cited to an ungained feature are judged at
#: setup, revision and the sheet; a Paladin's, Ranger's or Rogue's mastery
#: kind is admitted in play when the character is proficient with it), so
#: the adapter version moves.
#: CRD Issue 15d (#231) M1 combat styles, on C26: ``-18`` and ``-25``
#: are on ``main``. ``end_turn`` now executes Loathsome Limbs at any turn's
#: end (:mod:`.troll_limbs`): it reads the Bloodied predicate, creates the
#: severed Troll Limb with its printed Hit Points and places it in the
#: Initiative order, so those rules join its governing set (its own, not the
#: turn procedure ``begin_turn`` shares) and its fingerprint moves. Magic
#: Resistance now turns on whether the forcing effect is magical, settled
#: by ``weapon_attack`` (a mastery save, nonmagical), ``creature_attack``
#: and ``creature_save_effect``: each governs the Magical Effect rule
#: (``glossary.magical_effect``), so their three fingerprints move. The
#: exclusion of a creature's creation is narrowed. The manifest version
#: moves (``review-15d-m1/m1-c26-cert/``). Runtime behaviour changed too
#: (Exhaustion's typed D20 Test reduction on checks, Initiative, saves, death
#: saves, contests and attacks; Magic Resistance settled by the forcing
#: effect's reviewed magical classification; the Fighting Style feats'
#: choice, legality and repair, and Archery, Defense, Great Weapon Fighting
#: and Two-Weapon Fighting in play, each executed only where the binding
#: types it, C26, and refused by name where it applies otherwise), so the
#: adapter version moves.
#: CRD Issue 15d (#231) M1 playability evidence, still on C26: ``-19`` and
#: ``-26`` are on ``main``. No fact, operation, governing set, pin or
#: exclusion moved (``review-15d-m1/m1-cert/``), so the manifest stays.
#: Runtime behaviour changed (an unmade Weapon Mastery choice refuses an
#: attack it could cover; Legendary Resistance holds only a save a die can
#: fail; a creature's conditional condition Immunity refuses that condition
#: by name and no longer holds its damage; an Orc's later damage in a Turn
#: is judged on the earlier operations' summed bounds; the Invisible
#: Stalker's standing Invisible gives Advantage on its Initiative, at a start
#: and on joining, and counts as Invisible in attack rolls by or against it;
#: an attack roll's hit a Lich's, Mage's or Archmage's Protective Magic could
#: answer refuses unless its Reaction is spent, it cannot take one or its
#: typed uses are spent; a Fighting Style feat through an Ability Score
#: Improvement is judged at the sheet and in play; identical faulty sheet
#: entries are repaired together), so the adapter version moves.
#: CRD Issue 15d (#231) M1 creature reactions, still on C26: ``-19`` and
#: ``-27`` are on ``main``. A Sphinx of Wonder's Burst of Ingenuity lets a
#: check, save or Initiative roll only while its Reaction is spent, so the
#: nine operations whose rollers it reads now govern the Reaction rule
#: (:data:`_ROLL_REACTION_OPERATIONS`) and their fingerprints move; no other
#: set, pin or exclusion moved (``review-15d-m1/m1-reactcert/``), and the
#: manifest version moves. Runtime behaviour changed too (an attack roll a
#: creature's untyped Reaction could answer, the target's Parry and kin or a
#: Shield Guardian's Protection, refuses before any die; Split refuses damage
#: its Reaction could answer, on true damage bounds; Relentless Endurance's
#: Turn gate counts Temporary Hit Points; a Marilith's Reaction taken in the
#: active turn rules out its Parry, and its Opportunity Attack on a Reaction
#: from an earlier turn, or one that would end its Ready, refuses, as does a
#: Hydra's that its Reactive Heads may give, and either still counts as a
#: provoker of a GameMaster creature's move; a check,
#: save or Initiative Burst of Ingenuity could answer refuses; the GameMaster
#: contract for ``auras_in_range`` holders, prompt v50), so the adapter
#: version moves.
#: CRD Issue 15d (#231) M1 Reaction choices: ``-20`` and ``-28`` are on
#: ``main``. A GameMaster-chosen Parry, Burst of Ingenuity and a Marilith's
#: Reactive renewal execute where the bound release types them (C27), so the
#: six operations that may now decide one (:data:`_ANSWERING_OPERATIONS`)
#: govern the Reaction timing rule and the Ready a take ends or keeps, their
#: fingerprints move, and :data:`EXCLUSIONS` names what stays held
#: (``review-15d-m1/m1-c27-cert/``); both versions move.
#: CRD Issue 15d (#231) M1 Reaction resolution, still on C27: ``-21`` and
#: ``-29`` are on ``main``. Burst of Ingenuity now answers a contest's and an
#: Initiative roll's dice too, so ``contest``, ``start_encounter`` and
#: ``join_encounter`` join :data:`_ANSWERING_OPERATIONS` and their
#: fingerprints move; several holders in range may each answer one roll and
#: a turn start inside one delivery renews a Reaction there (``begin_turn``
#: governs that rule already; no pin moves), so :data:`EXCLUSIONS` moves; the
#: GameMaster states a contest's or an
#: Initiative roll's range per roller (``reaction_coverage``, prompt v52)
#: (``review-15d-m1/m1-reaction-resolution-cert/``); both versions move.
#: CRD Issue 15d (#231) M1 Reaction coverage, still on C27: ``-22`` and
#: ``-30`` are on ``main``. Burst of Ingenuity now answers the ``initiative``
#: operation's roll, first aid's check and a turn start's death save (its
#: +2 counts toward the 10; a natural 1 or 20 stays the face), so
#: ``initiative``, ``stabilize``, ``begin_turn`` and ``death_saving_throw``
#: join :data:`_ANSWERING_OPERATIONS` and their fingerprints move, and
#: :data:`EXCLUSIONS` moves (``review-15d-m1/m1-reaction-coverage-cert/``);
#: both versions move.
#: CRD Issue 15d (#231) M1 remainder, still on C27: ``-23`` and ``-31`` are
#: on ``main``. ``start_encounter``, ``join_encounter`` and ``begin_turn``
#: now place a Giant Fly whose recorded origin is the Figurine of Wondrous
#: Power's own entry immediately after its creator, only when stated
#: unridden. The figurine is certified per read through the pinned
#: dependency (:data:`ITEM_CREATURES`), so with that figurine disabled or
#: touched by an override the fly is refused before any die, never rolled;
#: a narrated fly with no summon origin is no figurine creation and still
#: rolls its printed Initiative. Runtime behaviour changed too: a creature's
#: close_door answering its readied door spends its Reaction in the Turn's
#: preflight ledger, as delivery does; a refused Turn's player-facing summary
#: is disclosed through the party's view (another creature's trait, state,
#: Reaction or uses, an unseen or unplaced creature, a hidden fall, reworded
#: generically); and a check, save, attack or other read of an ability an
#: open background or held-feat increase may raise refuses before any die
#: until the sheet records the choice. No governing set or fingerprint moved;
#: the manifest gains the pin and its descriptions and :data:`EXCLUSIONS`
#: move, so both versions move. One bump for the whole M1 remainder PR.
#: CRD Issue 15d (#231) M1 owner play and legality, still on C27: ``-24`` and
#: ``-32`` are on ``main``. No fact, operation, governing set, pin, exclusion
#: or description moved, so the manifest stays. Runtime behaviour changed
#: (:mod:`.open_maximum`): while an open background or held-feat increase may
#: raise Constitution, and so the Hit Point maximum, damage whose most could
#: kill by that maximum, a Bloodied or missing-Hit-Points read the raise could
#: flip and a Long Rest's restoration refuse before any die naming the sheet
#: choice, and the sheet repair asks for it before lowering the maximum or
#: holding a reduction; a feat's ability minimum must be met when it is taken
#: (its own increase never qualifies it, and an order the sheet does not
#: record refuses by name), a feat selected twice without a Repeatable
#: subsection is illegal, and a background's fixed feat is never offered for
#: removal; an operation that can change a mover's Hit Points in a Turn whose
#: move fell refuses before its dice, needing a later Turn (the delivery-level
#: refusal stays the backstop); and every drop or death bound the damage
#: preflight hands a held trait (open maximum, Relentless Endurance and its
#: Turn sum, Gift of the Protectors, Death Burst, Multiple Heads, Loathsome
#: Limbs, Dark One's Blessing) is the most the target can take after each
#: type's response, a type chosen at use doubled. So the adapter version moves.
#: CRD Issue 15d (#231) M2, after #268: ``-25`` and ``-34`` are on
#: ``main``. No operation's governing set, pin, exclusion or description
#: moved (C31 moves none, ``.claude-pr/m2-next/cert31/``), so the manifest
#: stays. Runtime behaviour changed: a creature ending its own turn in
#: another's space has the Prone condition unless Tiny or larger, read
#: per use from C31 (:mod:`.shared_space`), which lifts the shared-landing
#: hold; a flier's fall die is its owner's, and a resumed fall that asks is
#: held to a checkpoint; a GameMaster-run Orc companion's Relentless
#: Endurance is the GameMaster's choice, and a companion bound as a monster
#: holds none unless treated as a character. So the adapter version moves.
MANIFEST_VERSION = "15b-manifest-25"
ADAPTER_VERSION = "15b-d20-35"


class RefusalKind(StrEnum):
    """Why a proposed mechanic did not run (AC5)."""

    UNSUPPORTED_CAPABILITY = "unsupported_capability"
    MISSING_STATE = "missing_state"
    MISSING_AUTHORITY = "missing_authority"
    STALE_BINDING = "stale_binding"
    INCOMPATIBLE_CERTIFICATION = "incompatible_certification"
    INVALID_SELECTION = "invalid_selection"
    #: A player-rolled die where no action-resolution sequence can be
    #: persisted (CRD Issue 15b's service is not wired).
    PLAYER_ROLL_UNSUPPORTED = "player_roll_unsupported"


class AdjudicationRefusal(AdjudicationPassError):
    """A typed, visible refusal. Raised before any dice or effect."""

    def __init__(self, kind: RefusalKind, detail: str) -> None:
        self.kind = kind
        self.detail = detail
        super().__init__(f"[{kind.value}] {detail}")


class Operation(StrEnum):
    """The roster's operations, as the GameMaster may name them."""

    FIXED_DC_CHECK = "fixed_dc_check"
    DIFFICULTY_CHECK = "difficulty_check"
    SAVING_THROW = "saving_throw"
    TOOL_CHECK = "tool_check"
    INITIATIVE = "initiative"
    WEAPON_ATTACK = "weapon_attack"
    DEATH_SAVING_THROW = "death_saving_throw"
    STABILIZE = "stabilize"
    BEGIN_TURN = "begin_turn"
    END_TURN = "end_turn"
    STABLE_RECOVERY = "stable_recovery"
    CREATURE_ATTACK = "creature_attack"
    CREATURE_SAVE_EFFECT = "creature_save_effect"
    KNOCKOUT_RECOVERY = "knockout_recovery"
    CREATURE_SPECIES = "creature_species"
    CONTEST = "contest"
    START_ENCOUNTER = "start_encounter"
    END_ENCOUNTER = "end_encounter"
    LEAVE_ENCOUNTER = "leave_encounter"
    JOIN_ENCOUNTER = "join_encounter"
    DECLINE_REACTION = "decline_reaction"
    CREATURE_MOVE = "creature_move"
    READY = "ready"
    CLOSE_DOOR = "close_door"
    RAGE = "rage"
    REST = "rest"
    #: #231 M2 D4 (:mod:`.recovery`): each refuses by name on a binding that
    #: does not type it (C27).
    SECOND_WIND = "second_wind"
    LAY_ON_HANDS = "lay_on_hands"
    HEALING_ITEM = "healing_item"
    #: #231 M2 P1-06 (:mod:`.martial`): refused by name where untyped (C27).
    ACTION_SURGE = "action_surge"
    #: #231 M2 P1-04 (:mod:`.grapple`): ending a grapple, by escape or by the
    #: grappler's release; refused by name where untyped (C27).
    ESCAPE_GRAPPLE = "escape_grapple"
    RELEASE_GRAPPLE = "release_grapple"
    #: #231 M2 everyday (:mod:`.everyday`): the Help action's attack option.
    HELP = "help"
    #: #231 M2 everyday (:mod:`.dodge`): the Dodge action, or Patient Defense.
    DODGE = "dodge"
    #: #231 M2 everyday (:mod:`.hide`): the Hide action's Stealth check.
    HIDE = "hide"
    #: #231 M2 everyday (:mod:`.hide`): the Search action, or an enemy
    #: creature's search for a hidden character.
    SEARCH = "search"
    #: #231 M2 (:mod:`.species_traits`): Draconic Flight, Large Form and
    #: Adrenaline Rush; Breath Weapon. Each refuses by name where untyped (C27).
    SPECIES_TRAIT = "species_trait"
    BREATH_WEAPON = "breath_weapon"
    #: #231 M2 gear (:mod:`.don_doff`): donning or doffing armor or a Shield,
    #: its source time attested by the GameMaster; refused by name until C28
    #: types the times.
    DON_DOFF = "don_doff"
    #: #231 M2 gear (:mod:`.item_grant`): the GameMaster's grant of gear in
    #: play, once per key.
    ITEM_GRANT = "item_grant"
    #: #231 M2 gear (:mod:`.purchase`): a purchase in play at table price.
    PURCHASE = "purchase"
    #: #231 M2 gear (:mod:`.light`): a Candle, Torch, Lamp or Lantern lit,
    #: burned by attested time, hooded or put out.
    LIGHT_SOURCE = "light_source"
    #: #231 M2 gear (:mod:`.thrown`): Acid, Holy Water or a Net thrown in
    #: place of one attack of the Attack action.
    THROWN_ITEM = "thrown_item"
    #: #231 M2 gear (:mod:`.burning`): putting out a subject's Burning.
    BURNING = "burning"
    #: #231 M2 gear (:mod:`.gear_use`): Antitoxin drunk, Basic Poison coated.
    GEAR_USE = "gear_use"
    #: #231 M2 gear (:mod:`.hazards`): Caltrops, Ball Bearings or Oil spread
    #: on the ground off the map, entered, lit and recovered.
    HAZARD = "hazard"
    #: #231 M2 Paladin (:mod:`.channel_divinity`): Divine Sense, and Sacred
    #: Weapon's end and time (it starts on a ``weapon_attack``). Refused by
    #: name where untyped (C27).
    CHANNEL_DIVINITY = "channel_divinity"


#: #231 M2 (party contract K-03, F-03): the operations a classed companion
#: may take as ``RollProposal.actor``; any other refuses the whole Turn
#: before any die. A rest is its own (A-20; its choices the GameMaster's,
#: A-21). A contest (its event ledger names the sequence's character) and a
#: move (S6) are not open yet.
COMPANION_OPERATIONS: frozenset[str] = frozenset(
    {
        Operation.WEAPON_ATTACK.value,
        Operation.FIXED_DC_CHECK.value,
        Operation.DIFFICULTY_CHECK.value,
        Operation.SAVING_THROW.value,
        Operation.TOOL_CHECK.value,
        Operation.DEATH_SAVING_THROW.value,
        Operation.RAGE.value,
        Operation.REST.value,
        Operation.BEGIN_TURN.value,
        Operation.END_TURN.value,
        # #231 M2 D4: the companion's own feature, pool or held item; its
        # choices the GameMaster's (decider = the companion).
        Operation.SECOND_WIND.value,
        Operation.LAY_ON_HANDS.value,
        Operation.HEALING_ITEM.value,
        # #231 M2 everyday: the companion's own Help; allies the GameMaster's.
        Operation.HELP.value,
        Operation.DODGE.value,
        Operation.HIDE.value,
        Operation.SEARCH.value,
        # #231 M2 P1-06: the companion's own Action Surge, on its own turn.
        Operation.ACTION_SURGE.value,
        # #231 M2 S6 (K-08, A-44): its own move on the map, and its answer
        # to a creature's move leaving its reach (its Opportunity Attack is
        # a weapon_attack).
        Operation.CREATURE_MOVE.value,
        Operation.DECLINE_REACTION.value,
        # #231 M2 P1-04: its own escape (its check the GameMaster's choice)
        # and its free release of a grapple it holds.
        Operation.ESCAPE_GRAPPLE.value,
        Operation.RELEASE_GRAPPLE.value,
        # #231 M2 (hero lane): the companion's own species traits; its
        # choices the GameMaster's (decider = the companion).
        Operation.SPECIES_TRAIT.value,
        Operation.BREATH_WEAPON.value,
        # #231 M2 gear: the companion's own armor or Shield.
        Operation.DON_DOFF.value,
        # #231 M2 gear: the companion's own light source.
        Operation.LIGHT_SOURCE.value,
        Operation.THROWN_ITEM.value,
        Operation.BURNING.value,
        Operation.GEAR_USE.value,
        Operation.HAZARD.value,
        # #231 M2 Paladin: the companion's own Channel Divinity.
        Operation.CHANNEL_DIVINITY.value,
    }
)


class CapabilityStatus(StrEnum):
    EXECUTABLE = "executable"
    #: Its accepted authority exists (native C5), but this adapter version does
    #: not execute it yet; ``held_by`` names what it waits on. Refused as
    #: unsupported capability, never counted as coverage.
    HELD = "held"


@dataclass(frozen=True)
class Capability:
    operation: Operation
    status: CapabilityStatus
    inputs: str
    effects: str
    held_by: str = ""
    #: Expected :func:`governing_fingerprint` under the certified release.
    fingerprint: str = ""


#: The source-fixed-DC check identities admitted for execution: a typed
#: ``ability_check`` fact (``dc_kind`` fixed) that is the only fact on its
#: component, so success or failure is the whole mechanical result. Identities
#: whose component also states an effect (Difficult Landing's Prone, Falling
#: Off, Hide's Invisible, Starvation's Exhaustion) or a zero-HP target
#: (Stabilizing, Knocking Out) stay held with the operations that own them.
FIXED_DC_CHECKS: tuple[tuple[str, str], ...] = (
    ("glossary.climbing", "difficult_climb"),
    ("glossary.long_jump", "low_obstacle"),
    ("glossary.swimming", "rough_water"),
)

#: Every tool component of the accepted Tools catalogue (native C5): each has a
#: ``tool_entry`` and one ``tool_activity`` per printed Utilize activity, either
#: directly (one activity) or one option per activity.
TOOL_COMPONENTS: tuple[tuple[str, str], ...] = (
    *(
        ("equipment.tools", c)
        for c in (
            "brewers_supplies", "carpenters_tools", "cartographers_tools",
            "cobblers_tools", "cooks_utensils", "disguise_kit", "forgery_kit",
            "glassblowers_tools", "masons_tools", "navigators_tools",
            "painters_supplies", "potters_tools",
        )
    ),
    *(
        (f"equipment.tools.{c}", c)
        for c in (
            "alchemists_supplies", "calligraphers_supplies", "gaming_set",
            "herbalism_kit", "jewelers_tools", "leatherworkers_tools",
            "musical_instrument", "poisoners_kit", "smiths_tools",
            "thieves_tools", "tinkers_tools", "weavers_tools",
            "woodcarvers_tools",
        )
    ),
)  # fmt: skip

#: Per-operation procedure and tables beyond the shared check procedure.
_DIFFICULTY_TABLE = (("play.d20_tests", "typical_dcs"),)
_TOOL_PROCEDURE = (("play.proficiency", "tool_proficiency"), *TOOL_COMPONENTS)
_INITIATIVE_PROCEDURE = (("play.combat", "initiative_roll"),)
#: Starting a tracked encounter (issue #211 M2, ADR-015b 15b-48): the
#: Initiative roll, surprise's Disadvantage on it, ties (GameMaster latitude,
#: recorded), the order and the turns it schedules.
_ENCOUNTER_PROCEDURE: tuple[tuple[str, str], ...] = (
    *_INITIATIVE_PROCEDURE,
    ("glossary.surprise", "surprised"),
    ("play.combat", "ties"),
    ("play.combat", "initiative_order"),
    ("glossary.initiative", "turn_order"),
    ("play.combat", "rounds_and_turns"),
    # Combat entry (CRD Issue 15d): a newcomer's Hit Points are the number
    # its stat block prints.
    ("monsters.parts_of_a_stat_block", "hit_points"),
    # And a creature rolls with the Initiative modifier its stat block prints.
    ("monsters.parts_of_a_stat_block", "initiative"),
    # A creature its spell places on its creator's count (#231 M1, C11):
    # the creating component the placement is read from.
    ("spells.animate_objects", "effect"),
    ("spells.find_steed", "effect"),
    ("spells.giant_insect", "effect"),
    ("spells.summon_dragon", "effect"),
)
#: Ending one, or a combatant leaving its order.
_ENCOUNTER_END_PROCEDURE: tuple[tuple[str, str], ...] = (
    ("play.combat", "ending_combat"),
    ("play.combat", "initiative_order"),
    ("play.combat", "rounds_and_turns"),
)
_DAMAGE = "play.damage_and_healing"
#: The weapon attack's procedure and tables beyond the check procedure; every
#: component of the weapon, armor and Rules Glossary condition records is
#: governing too (see :func:`_governing`).
_WEAPON_ATTACK_PROCEDURE: tuple[tuple[str, str], ...] = (
    ("play.d20_tests", "attack_ability_modifier"),
    ("play.d20_tests", "natural_1"),
    ("play.d20_tests", "natural_20"),
    ("play.d20_tests", "base_ac"),
    ("play.d20_tests", "only_one_base_ac"),
    ("play.proficiency", "weapon_proficiency"),
    ("play.combat", "cover_degrees"),
    ("play.combat", "cover_selection"),
    ("play.combat", "close_combat"),
    ("play.combat", "unseen_attacker"),
    ("play.combat", "unseen_target"),
    (_DAMAGE, "damage_rolls"),
    (_DAMAGE, "critical_hits"),
    (_DAMAGE, "lost_first"),
    (_DAMAGE, "hit_points"),
    (_DAMAGE, "falling_unconscious"),
    (_DAMAGE, "monster_death"),
    (_DAMAGE, "massive_damage"),
    (_DAMAGE, "damage_at_0_hit_points"),
    (_DAMAGE, "stable"),
    (_DAMAGE, "order_of_application"),
    (_DAMAGE, "knocking_out"),
    ("play.combat", "rounds_and_turns"),
    ("glossary.resistance", "halving"),
    ("glossary.vulnerability", "doubling"),
    ("glossary.immunity", "no_effect"),
)
_WEAPON_ATTACK_RECORD_PREFIXES = ("equipment.weapons", "equipment.armor")
#: Berserker Retaliation's attack (#231 M1, C23), a ``weapon_attack``: the
#: Unarmed Strike it may use (reach, effect options, the Damage option it
#: executes) and the Reaction it spends, as the Sojourner's Opportunity
#: Attack does. The feature itself is per-subject (``certify_template``).
_RETALIATION_PROCEDURE: tuple[tuple[str, str], ...] = (
    ("glossary.unarmed_strike", "definition"),
    ("glossary.unarmed_strike", "effect_choice"),
    ("glossary.unarmed_strike", "damage_option"),
    ("glossary.reaction", "reaction"),
)
#: The Bloodied predicate (``damage.bloodied``): the universal procedure and
#: the Hit Point rules it reads, for every operation a Bloodied trait,
#: hit-effect damage or save can turn on.
_BLOODIED_PROCEDURE: tuple[tuple[str, str], ...] = (
    ("glossary.bloodied", "bloodied"),
    ("play.damage_and_healing", "bloodied"),
    ("play.damage_and_healing", "hit_points"),
    ("play.damage_and_healing", "temporary_hit_points"),
)
#: Whether the effect forcing a save is magical (#231 M1): the prose rule a
#: creature's Magic Resistance turns on, applied through the reviewed
#: classification of each forcing entry (``prose_holds.MAGICAL_EFFECTS``)
#: by every route that settles it (a creature's rider or save effect; a
#: weapon's mastery save, nonmagical).
_MAGICAL_EFFECT: tuple[tuple[str, str], ...] = (
    ("glossary.magical_effect", "magical_effect"),
)
#: A Sphinx of Wonder's Burst of Ingenuity (#231 M1, :mod:`.burst`): a check,
#: save or Initiative it could answer rolls only while its Reaction is spent,
#: so these operations, whose rollers it reads, rest on the Reaction rule. The
#: attack and save-effect routes govern it already.
_ROLL_REACTION_OPERATIONS: frozenset[Operation] = frozenset(
    {
        Operation.FIXED_DC_CHECK,
        Operation.DIFFICULTY_CHECK,
        Operation.TOOL_CHECK,
        Operation.INITIATIVE,
        Operation.STABILIZE,
        Operation.CONTEST,
        Operation.START_ENCOUNTER,
        Operation.JOIN_ENCOUNTER,
        Operation.BEGIN_TURN,
    }
)
#: A creature's Reaction answering a roll once it shows (#231 M1, C27,
#: :mod:`.reaction_choices`): a GameMaster-chosen Parry on an attack roll that
#: hits, or Burst of Ingenuity on a check or a creature's save effect. These
#: operations decide it at the general timing ("immediately after its
#: trigger", ``playing-the-game.md``:697), and the take spends the Reaction a
#: Ready would use, ending that Ready or, for a typed per-turn holder, keeping
#: it until the start of its next turn (``glossary.ready/readied_reaction``,
#: ``coordination.react``). Berserker Retaliation, also decided at that
#: timing, rides on the two attack routes and the save effect. A contest's
#: and an Initiative roll's dice are answered the same way (``-30``), and
#: standalone Initiative's, first aid's and a turn start's death save
#: (``-31``). ``service._ANSWERABLE`` and every certificate
#: ``service._ANSWERABLE_ONCE_CERTIFIED`` rests on must stay within this set
#: (pinned by test).
_REACTION_ANSWER: tuple[tuple[str, str], ...] = (
    ("play.actions", "reaction_timing"),
    ("glossary.ready", "readied_reaction"),
)
_ANSWERING_OPERATIONS: frozenset[Operation] = frozenset(
    {
        Operation.WEAPON_ATTACK,
        Operation.CREATURE_ATTACK,
        Operation.FIXED_DC_CHECK,
        Operation.DIFFICULTY_CHECK,
        Operation.TOOL_CHECK,
        Operation.CREATURE_SAVE_EFFECT,
        Operation.CONTEST,
        Operation.START_ENCOUNTER,
        Operation.JOIN_ENCOUNTER,
        # -31: standalone Initiative (a Dexterity check), first aid's Wisdom
        # (Medicine) check and a turn start's death save (a saving throw,
        # :1231), whose record carries the death save's certificate.
        Operation.INITIATIVE,
        Operation.STABILIZE,
        Operation.BEGIN_TURN,
        Operation.DEATH_SAVING_THROW,
    }
)
#: The typed ammunition supplies a weapon attack fires (C7 ``ammunition_supply``).
_AMMUNITION_SUPPLIES: tuple[tuple[str, str], ...] = tuple(
    (f"equipment.adventuring_gear.{name}", name)
    for name in ("arrows", "bolts", "bullets_firearm", "bullets_sling", "needles")
)
#: The creature types a target predicate reads (C8): each species' type (a
#: character's, and the Humanoid species a source-open creature may record)
#: and Find Familiar's source-qualified type choice. A creature's own type is
#: on its template, certified per subject.
_CREATURE_TYPES: tuple[tuple[str, str], ...] = (
    *(
        (f"character_origins.{name}", "creature_type")
        for name in (
            "dragonborn", "dwarf", "elf", "gnome", "goliath", "halfling",
            "human", "orc", "tiefling",
        )
    ),
    ("spells.find_familiar", "effect"),
)  # fmt: skip
#: The save procedure (prose-bound universal components, certified with the
#: operation that causes the save) and the typed rules it reads.
SAVE_PROCEDURE: tuple[tuple[str, str], ...] = (
    ("play.d20_tests", "saving_throws"),
    ("play.d20_tests", "save_ability_modifier"),
    ("play.d20_tests", "save_proficiency"),
    ("play.d20_tests", "save_dc"),
    ("play.proficiency", "saving_throw_proficiency"),
    ("glossary.saving_throw", "saving_throw"),
)
#: First aid (the Help action): stabilizing a dying creature, or ending a
#: knockout's Unconscious; and the recovery attestations (OD-15c-2).
_FIRST_AID_PROCEDURE: tuple[tuple[str, str], ...] = (
    ("play.d20_tests", "check_dc"),
    ("glossary.help", "assistance"),
    (_DAMAGE, "stabilizing"),
    (_DAMAGE, "knocking_out"),
    (_DAMAGE, "stable"),
    (_DAMAGE, "death_saving_throws"),
    (_DAMAGE, "falling_unconscious"),
)
_RECOVERY_PROCEDURE: tuple[tuple[str, str], ...] = (
    (_DAMAGE, "stable"),
    (_DAMAGE, "knocking_out"),
    (_DAMAGE, "death_saving_throws"),
    (_DAMAGE, "falling_unconscious"),
    ("glossary.short_rest", "short_rest"),
    ("glossary.short_rest", "interruptions"),
)
#: A creature's printed attack: the attack-roll procedure it shares with
#: weapon attacks, plus range and the creature-specific rules it reads.
_CREATURE_ATTACK_PROCEDURE: tuple[tuple[str, str], ...] = (
    ("play.combat", "long_range"),
    ("play.combat", "melee"),
    ("play.combat", "ranged"),
    ("play.combat", "reach"),
)
#: Action accounting (pipeline/rpg/economy.py): the turn's one action, the
#: Attack action's attack roll and the one Bonus Action an operation spends.
_ECONOMY_PROCEDURE: tuple[tuple[str, str], ...] = (
    ("glossary.action", "action"),
    ("glossary.attack", "attack_roll"),
    ("play.actions", "one_bonus_action"),
)
#: A generic two-participant contest (ADR-015b Group 17): the Owner-adopted
#: SRD 5.1 supplement S1's authored component, which states the comparison
#: and the tie, applied only through a binding whose override set carries it.
#: Without it the contest refuses as missing authority; a changed S1 moves
#: the fingerprint (incompatible certification).
CONTEST_COMPONENT: tuple[str, str] = ("play.d20_tests", "contest")
_CONTEST_PROCEDURE: tuple[tuple[str, str], ...] = (CONTEST_COMPONENT,)
#: An Opportunity Attack (issue #211 M2b, ADR-015b 15b-42): the attack a
#: Reaction allows, one Reaction until its taker's next turn, the default
#: reach the move leaves, and Disengage's exemption (pipeline/rpg/reactions.py).
_REACTION_PROCEDURE: tuple[tuple[str, str], ...] = (
    ("glossary.opportunity_attacks", "opportunity_attack"),
    ("glossary.reaction", "reaction"),
    ("glossary.reach", "default_reach"),
    ("glossary.disengage", "no_opportunity_attacks"),
)
#: The Ready action (issue #211 M2c, ADR-015b 15b-38, 15b-43): a trigger and
#: response readied with an action, the response taken as a Reaction right
#: after the trigger finishes or ignored, and a readied spell (refused).
_READY_PROCEDURE: tuple[tuple[str, str], ...] = (
    ("glossary.ready", "trigger_and_response"),
    ("glossary.ready", "trigger_resolution"),
    ("glossary.ready", "readied_reaction"),
    ("glossary.ready", "readied_spell"),
    ("glossary.ready", "readied_spell_dissipates"),
    ("glossary.reaction", "reaction"),
    ("glossary.action", "action"),
)
#: Shutting a door as a readied response: an object interaction.
_DOOR_PROCEDURE: tuple[tuple[str, str], ...] = (("play.combat", "interacting"),)

#: Entering or extending Rage (CRD Issue 15d): the one Bonus Action it
#: spends and the turns its duration counts. The feature's own records are
#: subject-specific authority, certified per subject (:func:`certify_template`).
_RAGE_PROCEDURE: tuple[tuple[str, str], ...] = (
    ("play.actions", "one_bonus_action"),
    ("play.combat", "rounds_and_turns"),
)
#: A rest's episode: starting it, its length and interruptions, resuming a
#: Long Rest, the Long Rest's benefits and the interval between Long Rests,
#: and the limit of one Heroic Inspiration a Long Rest's gain is held under.
_REST_PROCEDURE: tuple[tuple[str, str], ...] = (
    ("glossary.short_rest", "short_rest"),
    ("glossary.short_rest", "starting"),
    ("glossary.short_rest", "benefits"),
    ("glossary.short_rest", "interruptions"),
    ("glossary.long_rest", "long_rest"),
    ("glossary.long_rest", "starting"),
    ("glossary.long_rest", "benefits"),
    ("glossary.long_rest", "frequency"),
    ("glossary.long_rest", "interruptions"),
    ("glossary.long_rest", "resuming"),
    ("play.d20_tests", "only_one_heroic_inspiration"),
)

#: Regaining Hit Points by a feature or an item (#231 M2 D4, :mod:`.recovery`):
#: the user's Bonus Action on its turn, and a regain at 0 Hit Points (counters
#: reset, the fall's Unconscious ended). The feature's and item's own records
#: are per-subject templates (certified with the result).
_HEALING_PROCEDURE: tuple[tuple[str, str], ...] = (
    ("play.actions", "one_bonus_action"),
    ("play.combat", "rounds_and_turns"),
    (_DAMAGE, "death_saving_throws"),
    (_DAMAGE, "falling_unconscious"),
    # A Healer's Kit: the Utilize action and the Stable state it gives.
    ("glossary.action", "action"),
    (_DAMAGE, "stable"),
    # A touch reaches as far as the toucher's Unarmed Strike.
    ("glossary.unarmed_strike", "definition"),
)

#: Action Surge (#231 M2 P1-06, :mod:`.martial`): one more action on the
#: holder's turn. The feature's own record is a per-subject template.
_SURGE_PROCEDURE: tuple[tuple[str, str], ...] = (
    ("glossary.action", "action"),
    ("play.combat", "rounds_and_turns"),
)

#: The Help action (#231 M2 everyday, :mod:`.everyday`): its options, the
#: action it takes, and the turn its benefit lasts until the start of.
_HELP_PROCEDURE: tuple[tuple[str, str], ...] = (
    ("glossary.help", "assistance"),
    ("glossary.action", "action"),
    ("play.combat", "rounds_and_turns"),
)

#: The Dodge action (#231 M2 everyday, :mod:`.dodge`): its benefits and their
#: loss, the action it takes, and the turn they last until the start of.
_DODGE_PROCEDURE: tuple[tuple[str, str], ...] = (
    ("glossary.dodge", "dodge_benefits"),
    ("glossary.dodge", "benefits_lost"),
    ("glossary.action", "action"),
    ("play.combat", "rounds_and_turns"),
)

#: Sight from light, obscurement and senses (#231 M2 everyday, :mod:`.vision`):
#: the three light levels' obscurement, Darkvision, Blindsight and Truesight,
#: and Heavily Obscured's Blinded for seeing into it (:func:`.vision.typed`).
_VISION_PROCEDURE: tuple[tuple[str, str], ...] = (
    ("glossary.bright_light", "bright_light"),
    ("glossary.dim_light", "dim_light"),
    ("glossary.darkness", "darkness"),
    ("glossary.darkvision", "darkvision"),
    ("glossary.blindsight", "blindsight"),
    ("glossary.truesight", "truesight"),
    ("glossary.heavily_obscured", "heavily_obscured"),
)

#: A Wisdom (Perception) check's sight (#231 M2 everyday, :func:`.vision.
#: perception_sources`): vision, and Lightly Obscured's Disadvantage.
_PERCEPTION_SIGHT_PROCEDURE: tuple[tuple[str, str], ...] = (
    *_VISION_PROCEDURE,
    ("glossary.lightly_obscured", "lightly_obscured"),
)

#: What hiding is (#231 M2 everyday, :func:`.hide.typed`): its check with the
#: line-of-sight qualifier, what hidden means, and what ends it.
_HIDDEN_PROCEDURE: tuple[tuple[str, str], ...] = (
    ("glossary.hide", "hide_check"),
    ("glossary.hide", "hidden"),
    ("glossary.hide", "stop_hiding"),
)

#: The Hide action (#231 M2 everyday, :mod:`.hide`): hiding, the Invisible
#: condition it gives, the action, and every enemy's sight judged by vision.
_HIDE_PROCEDURE: tuple[tuple[str, str], ...] = (
    *_HIDDEN_PROCEDURE,
    ("glossary.invisible", "attacks_affected"),
    ("glossary.action", "action"),
    *_VISION_PROCEDURE,
)

#: The Search action and a hidden subject's finding (#231 M2 everyday): the
#: Wisdom check, the GameMaster's DC band, hiding (a find reads the hider's
#: recorded hiding, whose typing includes its check) and what finding ends.
_SEARCH_PROCEDURE: tuple[tuple[str, str], ...] = (
    ("glossary.search", "search_check"),
    ("play.d20_tests", "typical_dcs"),
    *_HIDDEN_PROCEDURE,
    ("glossary.action", "action"),
    *_PERCEPTION_SIGHT_PROCEDURE,
    ("glossary.passive_perception", "passive_perception"),
)

#: An attack roll's sight both ways (#231 M2 everyday, :func:`.vision.
#: attack_sight`): vision, hiding (a hidden subject's Invisible, ended by its
#: attack roll) and Tremorsense pinpointing an unseen, unheard target (:func:
#: `.vision.tremor_typed`). Unseen Attackers and Targets are the weapon
#: procedure's.
_ATTACK_SIGHT_PROCEDURE: tuple[tuple[str, str], ...] = (
    *_VISION_PROCEDURE,
    *_HIDDEN_PROCEDURE,
    ("glossary.tremorsense", "tremorsense"),
)

#: Donning and doffing (#231 M2 gear, :mod:`.don_doff`): the armor table's
#: category paragraph (where the times are typed), the Shield's Utilize
#: action and the action it spends in combat.
_DON_DOFF_PROCEDURE: tuple[tuple[str, str], ...] = (
    ("equipment.armor.category", "category"),
    ("glossary.utilize", "utilize_action"),
    ("glossary.action", "action"),
)

#: Active species traits (#231 M2, :mod:`.species_traits`): the Bonus Action
#: an activation takes on the holder's turn, the Dash Adrenaline Rush takes,
#: and its Temporary Hit Points (they don't stack). The species record is a
#: per-subject template.
_SPECIES_TRAIT_PROCEDURE: tuple[tuple[str, str], ...] = (
    ("play.actions", "one_bonus_action"),
    ("play.combat", "rounds_and_turns"),
    ("glossary.dash", "extra_movement"),
    ("play.damage_and_healing", "temporary_hit_points"),
    ("play.damage_and_healing", "no_stacking_temporary"),
)

#: Actor-turn edges (contract G1): the turn structure they mark.
_TURN_PROCEDURE: tuple[tuple[str, str], ...] = (
    ("play.combat", "rounds_and_turns"),
    # The turn-bounded mastery effects an edge ends.
    ("equipment.weapons.sap", "sap"),
    ("equipment.weapons.slow", "slow"),
    ("equipment.weapons.vex", "vex"),
)
#: The death save a dying subject makes when its turn begins, and what its
#: results lead to (Stable and its recovery, regaining a Hit Point).
_DEATH_SAVE_PROCEDURE: tuple[tuple[str, str], ...] = (
    *_TURN_PROCEDURE,
    ("glossary.saving_throw", "saving_throw"),
    ("glossary.death_saving_throw", "death_saving_throw"),
    (_DAMAGE, "death_saving_throws"),
    (_DAMAGE, "falling_unconscious"),
    (_DAMAGE, "stable"),
)
#: A typed Regeneration's regain at 0 as the creature's turn begins
#: (``damage.regenerate`` -> ``lifecycle._regain``): the counters reset and
#: the falling Unconscious ends. Prone after it (``glossary.unconscious``) is
#: governed for every operation through ``CONDITION_RECORDS``.
_RECOVERY_AT_ZERO: tuple[tuple[str, str], ...] = (
    (_DAMAGE, "death_saving_throws"),
    (_DAMAGE, "falling_unconscious"),
)

#: The release this adapter version was certified against: the accepted CRD
#: Issue 15d C31 successor (schema 43), by the projection identity it
#: derives; a store must publish it before it binds. Recertified from C30
#: (projection ``47a65e5a-…``) after #268 (``.claude-pr/m2-next/cert31/``):
#: C31 types ``play.combat/ending_in_occupied_space``'s trigger and its
#: size exception (``applies_when`` and one fact qualifier). Neither is
#: hashed by ``component_schema_id``, so no component id, template digest,
#: operation, fall, award, grapple, flight or S1 pin moved; the projection,
#: which hashes both, moved, and :mod:`.shared_space` reads the exact
#: clause per use. A story still bound to C30 is refused on its
#: projection. C30 was itself recertified from C29
#: (projection ``a79a4d5d-…``) within the #268 M2 bump: C30 is C29
#: under the schema-only lift ``5d-lift-schema-41-to-42`` (113 manifest rows
#: render their enumeration; no fact, no acceptance edit), so no component,
#: template digest, operation, fall, award, grapple, flight or S1 pin moved,
#: only the projection (``.claude-pr/m2-scratch/cert30.md``). A story still
#: bound to C29 is refused on its projection. C29 was itself recertified from C28
#: (projection ``23788f18-…``) for #231 M2, with the single M2 version bump
#: (``15b-manifest-25`` / ``15b-d20-34``): C29 adds the 309 printed Senses
#: grants (``sensory_capability``) on 257 creature stat blocks and nothing
#: else; creature templates are certified per read (:func:`certify_template`),
#: so their digests move and no operation's governing set does
#: (``.claude-pr/m2-scratch/cert29.md``). A story still bound to C28 is
#: refused on its projection. C28 was itself recertified from C27
#: (projection ``25e1654b-…``), LOCAL and intermediate: C28 adds 270 facts
#: in the approved scope, only additions, on 180 components of 124 records.
#: Two condition components every operation governs (``glossary.invisible/concealed``,
#: ``glossary.prone/attacks_against_affected``) gained typed facts, so every
#: operation fingerprint, ``fall_damage`` and the grapple set moved with
#: the data and are re-pinned; ``fall``, ``slow_fall_reaction``, the award
#: and :mod:`.rerolls`' S1 pins hold (``.claude-pr/m2-scratch/cert28.md``).
#: A story still bound to C27 is refused on its projection. C27 was itself
#: recertified from C26
#: (projection ``e2a302e9-…``): C27 types the seven Parry Reactions, the
#: Sphinx of Wonder's Burst of Ingenuity and the Marilith's Reactive: 9 facts
#: on 9 components of eight per-subject creature templates, in no shared
#: governing set, so no operation, fall or award fingerprint moved with the
#: data (``review-15d-m1/m1-c27-cert/recert/``); the six that moved, moved
#: with the code (see MANIFEST_VERSION). A story still bound to C26 is
#: refused on its projection. C26 was itself recertified from C25
#: (projection ``bca371d8-…``): C26 types the Fighting Style feats (Archery,
#: Defense, Great Weapon Fighting, Two-Weapon Fighting), the Fighter's,
#: Champion's, Paladin's and Ranger's style choices, and the Troll's
#: Loathsome Limbs: 15 facts on 15 components of nine per-subject records,
#: in no shared governing set, so no operation, fall or award fingerprint
#: moved with the data (``review-15d-m1/m1-c26-cert/recert/``); the four that
#: moved, moved with the code (see MANIFEST_VERSION). A story still bound to
#: C25 is refused on its projection. C25 was itself recertified from C24
#: (projection ``6f4cce5b-…``): C25 types the GameMaster's Heroic
#: Inspiration award on ``play.d20_tests`` and Aura of Protection, Aura
#: Expansion, Aura of Courage, Aura of Devotion and Mindless Rage on their
#: feature records. No operation or fall fingerprint moved; the award pin
#: moved (:data:`AWARD_FINGERPRINT`), and the auras are certified per subject
#: before they execute (:func:`.auras.executable`)
#: (``review-15d-m1/m1-c25-cert/recert/``). C24 was itself recertified from C23
#: (projection ``4e35ede4-…``): C24 adds 12 facts on 9 components
#: (Remarkable Athlete, Heroic Warrior, Heroic Rally, Thaumaturge,
#: Magician, Slow Fall, Dark One's Blessing, Relentless Endurance and the
#: Ring of Feather Falling), all on per-subject records (certified by
#: :func:`certify_template`) in no shared governing set, so no governing
#: set moved with the data (``review-15d-m1/recording-c24/recert/``); the two
#: fingerprints that moved, moved with the code (see MANIFEST_VERSION).
#: The M1 protections then widened two more governing sets on the same C24
#: with the code alone (``review-15d-m1/m1-protections/recert/``).
#: C23 was itself recertified from C22
#: (projection ``b5bfe933-…``): C23 adds 11 facts on 8 components. Heroic
#: Inspiration's reroll and cost and the one-die limit under Advantage or
#: Disadvantage are on ``play.d20_tests``, which every operation now governs
#: (the reroll follows a holder's die in the shared dice path), and the
#: Unarmed Strike's reach, effect options and Damage option, which
#: ``weapon_attack`` now governs with the Reaction a Retaliation spends
#: (``creature_save_effect`` governs that Reaction too): every fingerprint
#: moved and is re-pinned in the unpublished manifest
#: (``review-15d-m1/recording-c23/recert/``). Halfling Luck, Berserker
#: Retaliation and Gift of the Depths' Swim Speed are per-subject, certified
#: per read, a removed one refused by its contributor hold or, for the Swim
#: Speed, by :data:`GRANT_BASELINE`. C22 was itself recertified from C21
#: (projection ``cb7617d4-…``): C22 adds 55 sheet grants (Speed, Resistance
#: and Armor Class, with typed authority) on 23 components of nineteen
#: species, feat and class feature records, all per-subject (certified by
#: :func:`certify_template`) and in no shared governing set, so no governing
#: set moved with the data (``review-15d-m1/recording-c22/recert/``). With
#: it, ``start_encounter`` and ``join_encounter`` read C11's created-creature
#: turn on four spells' ``effect``: those join their governing set, so their
#: fingerprint is re-pinned and the manifest version moves; ``begin_turn``
#: reads Find Steed's for a steed's own turn, so it governs that one ``effect``
#: and is re-pinned too. C21 was itself
#: recertified from
#: C20 (projection ``70905440-…``): C21 adds five facts on five components
#: (Danger Sense's Dexterity-save Advantage, applying unless Incapacitated,
#: and the Troll's, Troll Limb's, Oni's and Shield Guardian's Regeneration),
#: all on per-subject records (certified by :func:`certify_template`) in no
#: shared governing set, so no governing set moved with the data
#: (``review-15d-m1/recording-c21/recert/``). With it, ``begin_turn`` executes
#: a typed Regeneration, whose regain at 0 reads the death-save counters'
#: reset and the falling Unconscious: those join its governing set (Prone
#: after Unconscious is already governed through ``CONDITION_RECORDS``), so
#: its fingerprint is re-pinned and the manifest version moves. C20 was
#: itself recertified from C19
#: (projection ``4b8a3123-…``): C20 adds six facts on four components
#: (Relentless Rage's save option, Persistent Rage's three replacements,
#: Feral Instinct's Initiative Advantage and the Hit Point ceiling on
#: ``play.damage_and_healing/receiving_healing``), in no shared governing set
#: on the recording head (the Barbarian features are certified per subject by
#: :func:`certify_template`; ``rage.py`` reads them), so no governing set or
#: fingerprint moved and the manifest and adapter versions stay
#: (``review-15d-m1/recording-c20/recert/``). C19 was itself recertified from C18
#: (projection ``9fd11116-…``): C19 adds seventeen facts on fourteen
#: components (Rage's three benefits, the rest rules, Trance, Resourceful,
#: Only One at a Time and Barbarian Unarmored Defense). The rest components
#: are in shared governing sets, so the ``rest``, ``knockout_recovery`` and
#: ``stable_recovery`` fingerprints moved and are re-pinned; the manifest and
#: adapter versions this unpublished branch introduced stay
#: (``review-15d-m1/recording-c19/recert/``). C18 was itself recertified
#: from C17
#: (projection ``e43087f2-…``): C18 adds only Rage's Heavy armor entry
#: restriction on ``classes.barbarian.rage/rage`` (certified per subject by
#: :func:`certify_template`, in no shared governing set and read by no
#: operation on the recording head), so no fingerprint moved and the versions
#: stayed (``review-15d-m1/recording-c18/recert/``). Integrated here, ``rage``
#: reads it through :func:`.rage.terms` for entry, under adapter
#: ``15b-d20-15``; ``rage``'s fingerprint is unchanged. C17 was itself
#: recertified from
#: C16 (projection ``ef142713-…``): C17 adds only the nine Rage and Primal
#: Knowledge facts on four components of ``classes.barbarian.rage`` and
#: ``classes.barbarian.primal_knowledge`` (certified per subject by
#: :func:`certify_template`, in no shared governing set), so no fingerprint
#: moved (``review-15d-m1/recording-c17/recert/``). On the recording head no
#: operation read them; integrated here, ``rage``, checks and saves read them
#: through :func:`.rage.terms`, and ``rage``'s fingerprint is unchanged on
#: C17. C16 was itself recertified from
#: C15 (projection ``82d3eacc-…``): C16 adds only the 336 creature profiles'
#: printed Experience Points (certified per subject by
#: :func:`certify_template`, in no shared governing set and read by no
#: operation), so no fingerprint moved and the versions stay
#: (``review-15d-m1/recording-c16/recert/``). C15 was itself recertified from
#: C14 (projection ``0c04114b-…``): C15 adds only the 12 class Primary Ability
#: facts on the classes' ``core_traits`` and the one multiclass prerequisite
#: on ``character_creation.multiclassing``, in no shared governing set and
#: read by no operation, so no fingerprint moved and the versions stay
#: (``review-15d-m1/recording-c15/recert/``). C14 was itself recertified from
#: C13 (projection ``9b87c94e-…``): C14 adds only the 20 Character Advancement
#: rows on ``character_creation.level_advancement``, in no shared governing
#: set and read by no operation, so no fingerprint moved and the versions stay
#: (``review-15d-m1/recording-c14/recert/``). C13 was itself recertified from
#: C12 (projection ``1093cf94-…``): C13 adds only the 43 Hit Point maximum facts
#: on 18 character-creation, species and class components, none in a shared
#: governing set, so no fingerprint moved and the versions stay
#: (``review-15d-m1/recording-c13/recert/``). C12 was itself recertified from
#: C11 (projection ``b6f63629-…``): C12 adds only the Shadow's, Vampire Spawn's
#: and Vampire's "while in sunlight" Disadvantage on their ``traits``
#: components, which are certified per subject by :func:`certify_template`
#: and are in no shared governing set, so no fingerprint moved and the
#: versions stay (``review-15d-m1/recording-c12/recert/``). C11 was itself
#: recertified from C10
#: (projection ``7670c4b3-…``), itself from C9 (``3703faf5-…``), C8
#: (``e4f8f4fb-…``), C7 (``8446ab6b-…``) and the native C5 successor
#: (``44f212d5-…``), by reviewing every governing component. C11 adds the 336
#: creature profiles' Initiative entries (certified per subject by
#: :func:`certify_template`, in no shared governing set), 58 subclass feature
#: gain levels (in no governing set) and 19 created-creature turn placements,
#: one of them on Find Familiar's effect, which ``creature_attack`` reads: that
#: one fingerprint moved (``review-15d-m1/recording-c11/recert/``).
CERTIFIED_RELEASE: tuple[UUID, str, UUID] = (
    UUID("1299484e-c72d-509b-bd8d-d0169ee1f8d2"),
    "5.2.1-corpus.8781d4e0-a3b",
    UUID("89a0913e-2c1d-5c0c-a9ad-f3fdb9884120"),
)

#: Procedure components the check executor implements (ADR-005d D3/ADR-015 D7:
#: execution is hand-authored adapter code, governed by the component it
#: implements), plus the typed tables it reads.
_CHECK_PROCEDURE: tuple[tuple[str, str], ...] = (
    ("play.d20_tests", "roll_1d20"),
    ("play.d20_tests", "add_modifiers"),
    ("play.d20_tests", "compare_to_target"),
    ("play.d20_tests", "check_ability_modifier"),
    ("play.d20_tests", "check_proficiency"),
    ("play.d20_tests", "check_dc"),
    ("play.d20_tests", "advantage_disadvantage"),
    ("play.d20_tests", "roll_two_d20s"),
    ("play.d20_tests", "no_stacking"),
    # Post-roll rerolls (#231 M1, C23): Heroic Inspiration's reroll and cost,
    # and the one-die limit under Advantage or Disadvantage that every reroll
    # obeys. They follow a holder's die in the shared dice path (rerolls.py),
    # whatever the operation, so every operation governs them. Halfling Luck
    # is per-subject (certified per read; its contributor holds back it up).
    ("play.d20_tests", "heroic_inspiration"),
    ("play.d20_tests", "rerolls"),
    ("play.six_abilities", "ability_modifiers"),
    ("play.six_abilities", "round_down"),
    ("play.proficiency.proficiency_bonus", "proficiency_bonus_bands"),
    ("play.proficiency.skill_proficiencies", "skill_proficiency"),
    ("glossary.expertise", "expertise"),
)

#: Conditions whose every component the executor consults (facts it applies)
#: or was reviewed as not touching the subject's own checks and saves.
CONDITION_RECORDS: tuple[str, ...] = tuple(
    f"glossary.{c}"
    for c in (
        "blinded", "charmed", "deafened", "exhaustion", "frightened", "grappled",
        "incapacitated", "invisible", "paralyzed", "petrified", "poisoned",
        "prone", "restrained", "stunned", "unconscious",
    )
)  # fmt: skip

MANIFEST: dict[Operation, Capability] = {
    Operation.FIXED_DC_CHECK: Capability(
        Operation.FIXED_DC_CHECK,
        CapabilityStatus.EXECUTABLE,
        inputs=(
            "an admitted source-fixed check identity; adjusted ability score; "
            "skill proficiency/expertise; proficiency-bonus band by level; "
            "Advantage/Disadvantage and automatic outcomes from recorded "
            "conditions; C24: Remarkable Athlete's Advantage on Strength "
            "(Athletics), and the Thaumaturge's or Magician's Wisdom bonus "
            "(minimum +1) on its Intelligence skills, the role read from the "
            "recorded extra cantrip; Exhaustion's typed D20 Test reduction "
            "per level (a level of 6 refused)"
        ),
        effects=(
            "success or failure against the typed DC; no state mutation but a "
            "reroll's (C23: Halfling Luck on a 1, or Heroic Inspiration expended, "
            "one die of Advantage or Disadvantage, offered after the die as on "
            "any operation rolling the holder's dice)"
        ),
        fingerprint="2a1862b081435e2812e4885db33e2db25bd0ef3d69ca39857000cdd40643fb0c",  # noqa: E501  # pragma: allowlist secret
    ),
    Operation.DIFFICULTY_CHECK: Capability(
        Operation.DIFFICULTY_CHECK,
        CapabilityStatus.EXECUTABLE,
        inputs=(
            "an ability, optionally a skill it governs, and a GameMaster-selected "
            "difficulty identity of the typed Typical DCs table; the same "
            "character inputs as a fixed-DC check; a Wisdom (Perception) "
            "check's sight where vision is typed (C28): the light at the space "
            "looked at (none when not by sight), Lightly Obscured's "
            "Disadvantage unless a sense lifts it, a space it can't see refused"
        ),
        effects=(
            "success or failure against the band's DC; no state mutation but a "
            "reroll's (as for a fixed-DC check)"
        ),
        fingerprint="3e85313022937c409a7bc2c15264d85ebb52bda03fb960b0cc7f26bb47fa7a10",  # noqa: E501  # pragma: allowlist secret
    ),
    Operation.SAVING_THROW: Capability(
        Operation.SAVING_THROW,
        CapabilityStatus.HELD,
        inputs="ability; a DC from the causing effect",
        effects="success or failure and the causing effect's consequence",
        held_by=(
            "a causing operation: a save is made by the mastery or creature "
            "effect that forces it (pipeline/rpg/saves.py), never named alone"
        ),
    ),
    Operation.TOOL_CHECK: Capability(
        Operation.TOOL_CHECK,
        CapabilityStatus.EXECUTABLE,
        inputs=(
            "a tool component and one of its typed activity identities, with "
            "the typed kind for a Gaming Set or Musical Instrument; that tool "
            "(and kind) held; validated tool proficiency, per kind for a "
            "Gaming Set or Musical Instrument"
        ),
        effects="success or failure against the activity's printed DC",
        fingerprint="135b365cc67cda41a4be3c0467c41ea464e23abf7c9231b7bc221960f4e5e122",  # noqa: E501  # pragma: allowlist secret
    ),
    Operation.INITIATIVE: Capability(
        Operation.INITIATIVE,
        CapabilityStatus.EXECUTABLE,
        inputs=(
            "the typed Initiative roll (a Dexterity check); Advantage/"
            "Disadvantage from typed condition facts, including Initiative's "
            "own; a Champion's Remarkable Athlete Advantage (C24); Exhaustion's "
            "typed D20 Test reduction, a character's or a creature's; a typed "
            "Burst of Ingenuity in range, asked after the die (-31)"
        ),
        effects="an Initiative total with outcome `undetermined`; no order",
        fingerprint="65a0319ee5c0382637c2b4478e67e0b29078810d624ae6b434dade22cad75eff",  # noqa: E501  # pragma: allowlist secret
    ),
    Operation.WEAPON_ATTACK: Capability(
        Operation.WEAPON_ATTACK,
        CapabilityStatus.EXECUTABLE,
        inputs=(
            "a wielded weapon instance of an accepted weapon record; a target "
            "character or creature of the story; the GameMaster's approved "
            "contextual facts (range band, cover, light, named enemies within 5 "
            "feet for a ranged attack, hand facts); validated proficiency and "
            "ability; for an Ammunition weapon, a held ammunition item whose typed "
            "supply serves it; as Berserker Retaliation (C23), offered after "
            "damage from a creature within 5 feet, a melee weapon in hand or "
            "the typed Unarmed Strike against that creature; the attacker's "
            "Exhaustion reduction (a mastery save's saver its own; that save "
            "is nonmagical, so a creature's Magic Resistance gives no "
            "Advantage on it); a Fighting Style feat the character holds "
            "through a gained style feature or another legal feat choice, "
            "read only where its clause applies and only as the binding types "
            "it (C26; otherwise refused by name): Archery's bonus with a "
            "Ranged weapon, Great Weapon Fighting's die floor with a Melee "
            "weapon held in two hands, Two-Weapon Fighting's ability modifier "
            "on a Light or Nick extra attack, and a target's Defense with "
            "worn armor; sight both ways where vision is typed (C28): the light "
            "at each space (a source either burns refusing a darker one), the "
            "distance (measured on the map when unstated), each character's "
            "recorded senses and conditions, a creature's printed senses where "
            "its stat block types them (C29; none printed: ordinary sight) and "
            "its sight stated where they are prose (C27, C28), each side's sight "
            "stated across a Heavily Obscured space between them unless "
            "Blindsight reaches, and whether an unseen, unheard target is where "
            "the attack is aimed or, within the attacker's Tremorsense, on the "
            "surface it touches (pinpointed, never seen)"
        ),
        effects=(
            "hit, miss or Critical Hit against the target's AC; damage with its "
            "responses, temporary HP and zero-HP consequences on the target; "
            "masteries; the Light and Nick extra attacks; one ammunition expended "
            "per attack, hit or miss, by CAS on the holding (none left removes "
            "it); a Retaliation spends the Reaction, its Unarmed Strike's Damage "
            "option rolling Strength plus Proficiency Bonus and dealing 1 plus "
            "Strength Bludgeoning; the Fiend Warlock's own reduction of an "
            "enemy to 0 gives Dark One's Blessing's Temporary Hit Points (C24; "
            "never stacked, the player choosing on a shown roll over another "
            "source's), and a holder the GameMaster names within 10 feet of "
            "an enemy this attack drops (enemies_within_10_feet, #231 M1) "
            "gains it as the reducer would; Unseen Attackers' Advantage and "
            "Unseen Targets' Disadvantage, hiding ended after the roll. Not "
            "yet: sight in Darkness or fog without typed vision (C27); an "
            "attack aimed where the target isn't (narrated, no roll); an "
            "Unarmed Strike outside Retaliation, its "
            "Grapple and Shove; the Blessing where another's drop is "
            "possible and enemies_within_10_feet is unstated, or a "
            "non-acting holder already holds another source's Temporary Hit "
            "Points (refused before any die)"
        ),
        fingerprint="3782f9c6c3fcadfd2a212eed8a44c8848711f3bc2177e8db7a7884a96e40e9c0",  # noqa: E501  # pragma: allowlist secret
    ),
    Operation.DEATH_SAVING_THROW: Capability(
        Operation.DEATH_SAVING_THROW,
        CapabilityStatus.EXECUTABLE,
        inputs=(
            "made by begin_turn, never named alone: a dying subject (0 Hit "
            "Points, not Stable, not dead) whose turn begins; Advantage/"
            "Disadvantage from typed condition facts; Exhaustion's typed "
            "reduction of the total and a typed Burst of Ingenuity's +2, asked "
            "after the die (-31) (the natural 1 and 20 stay the die's)"
        ),
        effects=(
            "a success or failure (a natural 1 two failures); three successes "
            "Stable with a rolled recovery interval; three failures death; a "
            "natural 20 regains 1 Hit Point, ending Unconscious and leaving Prone"
        ),
        fingerprint="9e72c0b7e128018fa865e800bc04807b6ac080ecaf57757b5030b648af92f1c7",  # noqa: E501  # pragma: allowlist secret
    ),
    Operation.STABILIZE: Capability(
        Operation.STABILIZE,
        CapabilityStatus.EXECUTABLE,
        inputs=(
            "the Help action's first aid: the acting character's typed Wisdom "
            "(Medicine) check against a dying subject (stabilizing) or a "
            "knocked-out one (knocking_out); the same character inputs as a "
            "check, a typed Burst of Ingenuity in range among them (-31)"
        ),
        effects=(
            "on a success, a dying subject becomes Stable with a rolled recovery "
            "interval, or a knockout's Unconscious ends, leaving it Prone"
        ),
        fingerprint="6d6dddf4efb30838566b2a5c567477e5cd35979ba994d4deef9662f8427d049e",  # noqa: E501  # pragma: allowlist secret
    ),
    Operation.STABLE_RECOVERY: Capability(
        Operation.STABLE_RECOVERY,
        CapabilityStatus.EXECUTABLE,
        inputs=(
            "the GameMaster's attestation of the total hours elapsed since a "
            "named Stable recovery instance began (OD-15c-2)"
        ),
        effects=(
            "once the rolled interval has elapsed: 1 Hit Point regained, "
            "Unconscious ended, Prone; the instance consumed"
        ),
        fingerprint="def36845fc41100e87e14d8a663f4a53e16735e8a3af347790135f9eb9ec273a",  # noqa: E501  # pragma: allowlist secret
    ),
    Operation.KNOCKOUT_RECOVERY: Capability(
        Operation.KNOCKOUT_RECOVERY,
        CapabilityStatus.EXECUTABLE,
        inputs=(
            "the GameMaster's attestation that the Short Rest a named knockout "
            "began was completed (OD-15c-2)"
        ),
        effects="the knockout's Unconscious ends, leaving the creature Prone",
        fingerprint="def36845fc41100e87e14d8a663f4a53e16735e8a3af347790135f9eb9ec273a",  # noqa: E501  # pragma: allowlist secret
    ),
    Operation.BEGIN_TURN: Capability(
        Operation.BEGIN_TURN,
        CapabilityStatus.EXECUTABLE,
        inputs=(
            "a character or creature of the story the GameMaster names, when no "
            "turn is active; at most one per delivered Turn; for a steed its "
            "spell made (Find Steed) whose creator is not Incapacitated, or a "
            "Giant Fly whose recorded origin is the Figurine of Wondrous Power "
            "whatever its creator's condition, the GameMaster's riding fact "
            "for it: its turn begins only unridden (a ridden steed is a "
            "controlled mount, and a ridden item creature's turn is not typed; "
            "neither is executed), and a missing or conflicting fact is "
            "refused, as is that fly's turn with the figurine disabled or "
            "touched by an override"
        ),
        effects=(
            "the subject's turn instance begins (an appended edge); a creature's "
            "typed Regeneration regains Hit Points (at 0 ending its fall's "
            "Unconscious, leaving it Prone; a typed Loathsome Limbs holder's "
            "missing limbs regrow, ending their Exhaustion) or, where it "
            "defers death, the "
            "creature dies; a Champion's Heroic Rally regains Hit Points while "
            "Bloodied with at least 1, and Heroic Warrior offers Heroic "
            "Inspiration in combat when it has none (C24; declinable; a hidden "
            "edge with that offer pending is refused); a dying subject makes "
            "its death save; a steed's "
            "turn records why it is its own (creator Incapacitated, or "
            "unridden) in its provenance"
        ),
        fingerprint="a91e22fd068a14ef602768736a155e12a39472cdb6d38f09e6604d257b4c7594",  # noqa: E501  # pragma: allowlist secret
    ),
    Operation.END_TURN: Capability(
        Operation.END_TURN,
        CapabilityStatus.EXECUTABLE,
        inputs=(
            "the subject whose turn is active; every creature of the story "
            "whose template types Loathsome Limbs (C26), read with the Turn"
        ),
        effects=(
            "its turn instance ends (an appended edge); each typed Loathsome "
            "Limbs holder that took 15+ Slashing during that turn and ends it "
            "Bloodied and alive, with a daily use left, spends one, gains an "
            "Exhaustion level per missing limb and has a Troll Limb created "
            "(printed Hit Points), placed right after it in a tracked fight; "
            "a severance reaching Exhaustion 6 is refused before any effect"
        ),
        fingerprint="7cb3863df189adfc0ecb5e4c596faa516b1ca09f2697b5e194cb9a8cfc9b4649",  # noqa: E501  # pragma: allowlist secret
    ),
    Operation.CREATURE_ATTACK: Capability(
        Operation.CREATURE_ATTACK,
        CapabilityStatus.EXECUTABLE,
        inputs=(
            "a continuing creature of the story and one of its template's printed "
            "attack entries admitted by the code-owned roster (roster.py); a "
            "target character or creature; the GameMaster's approved contextual "
            "facts (range band, cover, light, named enemies or allies within 5 "
            "feet, a charge, a follow-up attack, a Multiattack composition, "
            "and which characters each damaged creature is an enemy of and "
            "within 10 feet of: enemies_within_10_feet); the attacker's "
            "Exhaustion reduction; a character target's Defense (as for a "
            "weapon attack); a rider save against a creature's Magic "
            "Resistance, settled by the entry's reviewed magical "
            "classification (prose_holds.MAGICAL_EFFECTS); sight both ways as "
            "for a weapon attack (C28 vision), a hidden creature's attack "
            "ending its hiding"
        ),
        effects=(
            "hit, miss or Critical Hit against the target's AC; each damage term "
            "with responses and zero-HP consequences; a typed hit effect "
            "(condition, size limit, escape DC, turn-bounded duration, or a save "
            "against one, a Grappled-linked condition); every typed same-entry "
            "clause (creature_clauses.py); damage under Advantage or Bloodied; "
            "usage limits and Recharge; Multiattack with replacements; a save's "
            "creature-type and Elf exclusions from the target's accepted type "
            "(C8): a spared target takes the damage and makes no save; as an "
            "Opportunity Attack (issue #211 M2b), one melee entry at the "
            "trigger's reach against the mover, spending the creature's "
            "Reaction instead of an action; a damaged character's Berserker "
            "Retaliation offered after it (C23, a weapon_attack; untyped, that "
            "damage is held); an Orc dropped to 0 offered Relentless "
            "Endurance (C24: 1 Hit Point instead, once per Long Rest; a hidden "
            "drop saves it); a Fiend Warlock 3+ named within 10 feet of an "
            "enemy the attack drops gains Dark One's Blessing (C24, #231 M1; "
            "never stacked: the acting holder asked on a shown roll, a hidden "
            "one keeping what is held). Not executed (refused before any "
            "die): that drop possible with enemies_within_10_feet unstated, "
            "or a non-acting holder holding another source's Temporary Hit "
            "Points; speed "
            "changes, forced movement, legendary actions, a type or species not "
            "established (creature_types.py)"
        ),
        fingerprint="d7968cd154727f5b2bf5d1abcd2f8ebcba06cfc45096a7d1e2510be9e5461275",  # noqa: E501  # pragma: allowlist secret
    ),
    Operation.CREATURE_SAVE_EFFECT: Capability(
        Operation.CREATURE_SAVE_EFFECT,
        CapabilityStatus.EXECUTABLE,
        inputs=(
            "a continuing creature and one of its printed save-effect entries; "
            "the targets the GameMaster selects in its area (OD-15c-1); each "
            "target's save under its own binding; the entry's usage (Recharge, "
            "X/Day); enemies_within_10_feet, as for a creature attack; a "
            "target's Magic Resistance settled by the entry's reviewed magical "
            "classification (Advantage when listed, otherwise none); each "
            "saver's Exhaustion reduction"
        ),
        effects=(
            "damage rolled once: full on a failure, halved on a success when "
            "printed; a typed condition on a failure; the use spent; targets "
            "that must have a condition (from the source, or at all) and the "
            "GameMaster's enemies; a damaged character's Berserker Retaliation "
            "offered after it (C23, a weapon_attack; untyped, that damage is "
            "held); an Orc's Relentless Endurance as for a creature attack "
            "(C24); Dark One's Blessing for each holder named within 10 feet "
            "of an enemy it drops, as for a creature attack, applied holder "
            "by holder (a second gain the larger kept, never stacked); a "
            "typed creature Evasion. Not executed (refused): "
            "creature-type, "
            "sight, environment or trigger predicates, formula DCs, failure "
            "effects beyond a condition"
        ),
        fingerprint="0f13c01236d826661c04fa88520f00c40e117b11b2387bc49eb8261553837a82",  # noqa: E501  # pragma: allowlist secret
    ),
    Operation.CREATURE_SPECIES: Capability(
        Operation.CREATURE_SPECIES,
        CapabilityStatus.EXECUTABLE,
        inputs=(
            "a continuing creature whose template is a source-open Humanoid "
            "(monsters.md:55) and one accepted Humanoid species from the "
            "code-generated options (Owner decision 2026-10-13); no dice"
        ),
        effects=(
            "the creature's exact species recorded under its template and "
            "binding, by CAS when the Turn is delivered; read only by target "
            "predicates (the Ghoul's Elf exception). No traits, numbers or type "
            "change"
        ),
        fingerprint="21d3dfc7f20874c8c16ae86d1ed30dec4525f3c8e10693f8602070fc7426894a",  # noqa: E501  # pragma: allowlist secret
    ),
    Operation.CONTEST: Capability(
        Operation.CONTEST,
        CapabilityStatus.EXECUTABLE,
        inputs=(
            "two distinct participants of the story, each with an ability and an "
            "optional skill it governs; a character's check by the 15c check "
            "procedure; a creature's from its C9 printed Skills entry (a listed "
            "skill with its usual ability is the printed total, nothing added; "
            "an atypical ability refuses; unlisted or no skill: the ability "
            "modifier; no Skills fact: missing authority), less a "
            "participant's Exhaustion reduction; whether the acting "
            "character perceives the opposition; for a Wisdom (Perception) "
            "participant where vision is typed (C28), perception_sight (the "
            "light looked at, null where sight isn't relied on): Lightly "
            "Obscured's Disadvantage unless a sense lifts it"
        ),
        effects=(
            "a winner (the higher total) or a tie (equal totals: the prior "
            "situation is unchanged), and nothing else: no sheet, condition, "
            "damage, movement, attitude or resource change. The initiator's one "
            "action in an active turn; none outside one. A typed Burst of "
            "Ingenuity in its stated range of a participant may add 2 to that "
            "participant's total once the die shows (C27, -30), spending its "
            "Reaction and a use"
        ),
        fingerprint="7fd4b5ac8177b1cd99a54f4e555678f6189dd6a50d423b242c4b1a34adc7ef28",  # noqa: E501  # pragma: allowlist secret
    ),
    Operation.START_ENCOUNTER: Capability(
        Operation.START_ENCOUNTER,
        CapabilityStatus.EXECUTABLE,
        inputs=(
            "every combatant (the acting character and continuing creatures of "
            "the story; its characters are the acting one and open classed "
            "companions the GameMaster runs, so no tie is the players'); those "
            "surprised; the GameMaster's tie "
            "order over every combatant. A combatant with no mechanical "
            "instance names its stat block, read under the story's binding "
            "(printed Hit Points; CRD Issue 15d). A creature's Initiative is the "
            "Initiative roll with the modifier its stat block prints (C11's "
            "creature_initiative fact, never rebuilt from Dexterity; the "
            "printed score is not used); a stat block that prints none is "
            "refused. Identical creatures share one roll, unless the map "
            "hides one of them from the party or their Exhaustion differs (a "
            "typed Exhaustion reduction is added to the roll). A creature whose "
            "recorded "
            "origin is the spell that prints its stat block (Animate Objects, "
            "Giant Insect, Summon Dragon, Find Steed), with its creator "
            "recorded and not dismissed (and still holding the sustaining "
            "effect its origin records, if any), takes its spell's placement "
            "instead of a roll (C11's created_creature_turn). Its creator "
            "enters the fight with it. Find Steed's steed, its creator not "
            "Incapacitated, enters only on the GameMaster's riding fact that "
            "nobody rides it (Owner Decision 2026-12-05 D2 a): it then shares "
            "its creator's count, the tie ordered by the tie order; a ridden "
            "steed (controlled mount movement is not executed), and one with "
            "no riding fact or a conflicting one, is refused. The Figurine of "
            "Wondrous Power's Giant Fly (its own nested stat block, C27) "
            "recorded as made by the figurine's own entry, with its creator "
            "recorded and not dismissed, takes its turn immediately after its "
            "creator's with no die, only on the GameMaster's riding fact that "
            "nobody rides it; ridden or unstated it is refused, and so is such "
            "a fly with the figurine disabled or touched by an override (it "
            "never falls back to its printed Initiative). A narrated Giant Fly "
            "with no recorded origin is no figurine creation and rolls its "
            "printed Initiative as any creature. Every other recorded "
            "placement (another "
            "item's or a creature's creation, Simulacrum, a polymorph form), "
            "an origin naming a component that carries no placement, are "
            "refused before any die. No turn active, no encounter tracked"
        ),
        effects=(
            "every Initiative rolled on the dice rails (surprise: Disadvantage), "
            "ordered highest first with ties in the GameMaster's tie order; a "
            "placed creature takes its creator's total with no die and its "
            "turn immediately after its creator's, whatever the tie order "
            "(Find Steed's steed, while its creator is Incapacitated, "
            "likewise); an unridden steed with a capable creator takes its "
            "creator's total with no die, ordered among the tie as the tie "
            "order says, and recorded as the encounter's order (an appended "
            "event); each "
            "newcomer's instance created with it through the 2b state service; "
            "a turn then begins only for the next combatant, in a later Turn. "
            "A typed Burst of Ingenuity on its own roll or in its stated range "
            "of a roller may add 2 to that roll once the die shows (C27, -30; "
            "a shared roll's whole group), spending its Reaction and a use"
        ),
        fingerprint="ad76c1ba0005cfc1684a27f6ceae41458a1fcb2540910cd385fecd2783cb991a",  # noqa: E501  # pragma: allowlist secret
    ),
    Operation.JOIN_ENCOUNTER: Capability(
        Operation.JOIN_ENCOUNTER,
        CapabilityStatus.EXECUTABLE,
        inputs=(
            "a tracked encounter at the start of a round (no turn active, the "
            "top of the order next); the creatures joining it, each a "
            "continuing creature of the story or a newcomer naming its stat "
            "block; those unaware of the fight; the GameMaster's tie order "
            "over everyone in the fight afterwards, those already in it in "
            "their Initiative order; an arrival's typed Exhaustion reduction, "
            "as at a start. A creature its spell places takes the "
            "same placement as at a start, its creator arriving with it or "
            "standing in the order. Every other recorded placement is refused, "
            "and so is a stat block that prints no Initiative entry and is not "
            "so placed. The tie order's creatures already in the fight are "
            "read with the Turn"
        ),
        effects=(
            "each arrival's Initiative rolled on the dice rails (unaware: "
            "Disadvantage) and ranked among the recorded totals, which stand "
            "(an appended event); each newcomer's instance created with it; "
            "the round runs from the top of the new order; a placed arrival "
            "takes its creator's standing total with no die, immediately "
            "behind its creator; a creature placed behind its creator earlier "
            "stays there, and an arrival tied with that creator goes after it; "
            "Burst of Ingenuity as at a start, a holder whose Reaction is "
            "spent in the fight not asked"
        ),
        fingerprint="ad76c1ba0005cfc1684a27f6ceae41458a1fcb2540910cd385fecd2783cb991a",  # noqa: E501  # pragma: allowlist secret
    ),
    Operation.END_ENCOUNTER: Capability(
        Operation.END_ENCOUNTER,
        CapabilityStatus.EXECUTABLE,
        inputs="a tracked encounter with no turn active",
        effects=(
            "the encounter state cleared (an appended event); turns are free "
            "again (15c)"
        ),
        fingerprint="aca4e3c647fd0d19f0a45c61109dfeccd75bbecf9f9b1c8871e9b218090f56db",  # noqa: E501  # pragma: allowlist secret
    ),
    Operation.LEAVE_ENCOUNTER: Capability(
        Operation.LEAVE_ENCOUNTER,
        CapabilityStatus.EXECUTABLE,
        inputs=(
            "a combatant of the tracked encounter whose turn is not active "
            "(dead, fled or out of the fight, as the story establishes)"
        ),
        effects=(
            "it leaves the Initiative order (an appended event); the same "
            "combatant stays next, or a new round starts at the top"
        ),
        fingerprint="aca4e3c647fd0d19f0a45c61109dfeccd75bbecf9f9b1c8871e9b218090f56db",  # noqa: E501  # pragma: allowlist secret
    ),
    Operation.DECLINE_REACTION: Capability(
        Operation.DECLINE_REACTION,
        CapabilityStatus.EXECUTABLE,
        inputs=(
            "an Opportunity Attack trigger the scene lists, checked in code "
            "(reactions.py), for a creature the GameMaster controls"
        ),
        effects=(
            "the GameMaster's decision recorded with the Turn, no die rolled; "
            "the Reaction is not spent and the move goes on"
        ),
        fingerprint="69dc41ca23e09ab428a521f0e57909cfbb3f037edc6d96829bb897e96d34a962",  # noqa: E501  # pragma: allowlist secret
    ),
    Operation.CREATURE_MOVE: Capability(
        Operation.CREATURE_MOVE,
        CapabilityStatus.EXECUTABLE,
        inputs=(
            "a creature the GameMaster controls, on its own turn in the "
            "encounter, and the squares its route passes through; Dash and "
            "Disengage when it takes them"
        ),
        effects=(
            "the route walked in code with the map as it truly is, priced by "
            "the creature's template Speeds and conditions, no die rolled; its "
            "token moved, its movement spent and its action spent for Dash or "
            "Disengage. It pauses where it leaves the reach of the Sojourner's "
            "character or enters the squares their Ready names, for them to "
            "react; a route that would draw a GameMaster creature's "
            "Opportunity Attack is refused"
        ),
        fingerprint="4088725d5926ec6ea73fb8e563f1eac0e3ad1316449f327c4e350869b6498f15",  # noqa: E501  # pragma: allowlist secret
    ),
    Operation.READY: Capability(
        Operation.READY,
        CapabilityStatus.EXECUTABLE,
        inputs=(
            "the Sojourner's character, on its own turn in the encounter, "
            "naming squares a creature may enter (and that creature, if one) "
            "and the response: an attack with a weapon it carries, or "
            "shutting an open door"
        ),
        effects=(
            "its action spent and the Ready recorded (an appended event) until "
            "the start of its next turn or until it takes a Reaction; no die "
            "rolled"
        ),
        fingerprint="db0e85d4d77a45cb08fad3457f18a58374a5d3a0789c2db8edf1a75f47d78d38",  # noqa: E501  # pragma: allowlist secret
    ),
    Operation.CLOSE_DOOR: Capability(
        Operation.CLOSE_DOOR,
        CapabilityStatus.EXECUTABLE,
        inputs=(
            "a readied door response, right after the creature move whose "
            "route entered the Ready's squares, the character standing beside "
            "the open door; or a creature's readied door the Sojourner's move "
            "sets off (issue #211 M2c), naming that creature and its trigger"
        ),
        effects=(
            "the Sojourner asked whether to react; taken, their Reaction is "
            "spent and the door shut on the map, and the rest of the "
            "creature's route is walked against it. A creature's readied door "
            "spends its Reaction, in the Turn's preflight as on delivery, and "
            "shuts across the Sojourner's route. No die rolled"
        ),
        fingerprint="efcbca8d1560f0da45b0a0dca91ac526bb0cb3acb14894598ab3196b437aeac2",  # noqa: E501  # pragma: allowlist secret
    ),
    Operation.RAGE: Capability(
        Operation.RAGE,
        CapabilityStatus.EXECUTABLE,
        inputs=(
            "the acting character, on its own turn (outside initiative, a turn "
            "the GameMaster began), entering its Rage or extending it on the "
            "next turn at the player's direction; the player's own open "
            "election, while it stands, of whether its attacks extend it; or "
            "the GameMaster's attestation of the total game time since a "
            "named standing Rage was entered (Owner ruling A, on OD-15c-2), "
            "at any time; the Rage facts typed under the binding (entry cost "
            "and uses, duration, early end, extension, longest duration, "
            "Strength Advantage), refused while any is prose; the typed entry "
            "restriction (C18): entry in worn armor of its category refused "
            "before any use is spent, and entry refused on a binding that does "
            "not type it; Rage's combat benefits (C19: Rage Damage, Damage "
            "Resistance, No Concentration or Spells), executed only where the "
            "binding types all three"
        ),
        effects=(
            "entering or extending spends its Bonus Action; entering spends "
            "the typed uses (an absolute counter write), asks the player once, "
            "openly, whether its attacks extend it (where the binding types an "
            "attack means), and records the Rage until the end of its next "
            "turn with no time elapsed; extending moves that end one turn on; "
            "an election changes only that standing choice. Its turn edges "
            "end it. An attestation spends nothing, records a greater total on "
            "that Rage, changes nothing for the same total, refuses a lower "
            "one, and at the longest duration ends the Rage. While it stands, "
            "Strength checks and saving throws have Advantage and Primal "
            "Knowledge's skills may be checked with Strength at the player's "
            "choice; with the combat benefits typed, a weapon attack using the "
            "typed ability adds the Rage Damage of the Barbarian level (flat: "
            "not doubled on a Critical Hit, not added to Graze), damage of a "
            "typed type is Resisted (never past one halving), an attack roll "
            "against an enemy on a later turn of its own extends it as the "
            "player elected, and damage leaving a condition its typed early "
            "end names ends it in the same mutation. This operation rolls no "
            "die. Not executed (refused before any effect): on a binding not "
            "typing all three benefits, attacks by or against the raging "
            "character and damage to it; a save or hit effect imposing a "
            "condition that ends the Rage; Persistent Rage; damage to a "
            "raging holder of Relentless Rage; entry or extension while "
            "concentrating; spells (no cast operation). Rage Damage on an "
            "Unarmed Strike applies where one runs (a Retaliation, C23) and "
            "its typed means names it. Rest recovery of its uses: "
            "``rest``"
        ),
        fingerprint="95911ec648ed7290fd023a599489137bc163fc65e564d3ecd68cfe79bfe3ed7e",  # noqa: E501  # pragma: allowlist secret
    ),
    Operation.REST: Capability(
        Operation.REST,
        CapabilityStatus.EXECUTABLE,
        inputs=(
            "the GameMaster's steps of the acting character's one code-named "
            "rest, each naming its code-named current segment, outside combat "
            "and any turn (an interruption the application recorded is settled "
            "anywhere): start (a Long Rest: the game "
            "time since the last one ended, naming it), interrupt (the time "
            "rested in the running segment before it, and what stopped it when "
            "the application did not record it, with an exertion's own length), "
            "resume, finish (the time rested in the running segment, and the "
            "sleep and light activity, a typed trance, or a Short Rest's "
            "activity), abandon; the player's decisions on Hit Point Dice and on "
            "the rest's optional changes"
        ),
        effects=(
            "the rest's episode, recorded once per step; the rest's time on a "
            "standing Rage anchored to it, ending it at the typed longest "
            "duration, with or without benefits; Initiative rolled and "
            "damage taken stop a running rest as they happen; exertion stops a "
            "Long Rest only for its typed hours. Benefits, on a finish after the "
            "typed length or the species' typed alternative (plus the typed "
            "hours per interruption) within the typed activity bounds, or a "
            "Long Rest interruption after a fresh typed hour: a standing Rage "
            "ends; typed feature-use regains come back (Rage's; C24: "
            "Relentless Endurance's on a Long Rest); a "
            "Long Rest restores all lost Hit Points and gives the species' typed "
            "Heroic Inspiration (a duplicate already held is lost, the story "
            "having one player character). No die rolled. Refused "
            "before any effect: a binding without the typed rest rules, a start "
            "below the typed Hit Points, Unconscious, another active effect, "
            "each untyped benefit that would change the character (Hit Point "
            "Dice spent or spending, reduced maximum or ability score, "
            "Exhaustion, temporary Hit Points, spell slots this rest returns, "
            "untyped use recovery, an untyped Resourceful gain, Tireless), an "
            "optional change taken (Weapon Mastery, prepared spells, the High "
            "Elf cantrip and the others named), a Rage "
            "not anchored to the rest, and abandoning a rest with an "
            "interruption unsettled"
        ),
        fingerprint="9637f196c911351b39e80b804933952116df988a022d8927d1aba5930b844b7d",  # noqa: E501  # pragma: allowlist secret
    ),
    Operation.SECOND_WIND: Capability(
        Operation.SECOND_WIND,
        CapabilityStatus.EXECUTABLE,
        inputs=(
            "the acting Fighter (or the companion acting), on its own turn (outside "
            "initiative, a turn the GameMaster began), with a use left; the "
            "binding's typed Second Wind (C28: Bonus Action cost, 1d10 plus the "
            "Fighter level, its uses), refused by name while any is untyped"
        ),
        effects=(
            "spends its Bonus Action and one use (an absolute counter write); "
            "rolls the typed healing and regains it up to the effective Hit Point "
            "maximum (at 0 Hit Points: death saves reset, the fall's Unconscious "
            "ends, Prone stays); a dead user regains none. Rest recovery of its "
            "uses: ``rest``"
        ),
        fingerprint="7d2c2c9aa53c15549b0e03cd3a1b5df3c6292af2b3c9dee365e8e593f085b025",  # noqa: E501  # pragma: allowlist secret
    ),
    Operation.LAY_ON_HANDS: Capability(
        Operation.LAY_ON_HANDS,
        CapabilityStatus.EXECUTABLE,
        inputs=(
            "the acting Paladin (or the companion acting), on its own turn, "
            "touching itself or the subject the GameMaster names and states "
            "within its typed Unarmed Strike reach (recipient_within; the "
            "scene's map refuses a contradicted statement); the pool its sheet "
            "records; "
            "the player's choices (the Owner's ruling: the cure of Poisoned for "
            "its separate cost, then any legal amount); the binding's typed pool "
            "(C28 ``healing_pool``, Bonus Action cost), refused by name while "
            "untyped"
        ),
        effects=(
            "spends its Bonus Action; draws the points chosen from the pool (an "
            "absolute counter write); ends the target's Poisoned when the cure "
            "is chosen; the amount regained up to the effective maximum. No die. "
            "Refused before any effect: an unrecorded pool (never assumed full), "
            "an empty pool, no choice"
        ),
        fingerprint="7d2c2c9aa53c15549b0e03cd3a1b5df3c6292af2b3c9dee365e8e593f085b025",  # noqa: E501  # pragma: allowlist secret
    ),
    Operation.HEALING_ITEM: Capability(
        Operation.HEALING_ITEM,
        CapabilityStatus.EXECUTABLE,
        inputs=(
            "the acting character (or the companion acting), on its own turn, "
            "with an item it holds (healing_item_id): a potion drunk or given to "
            "the subject the GameMaster names and states within 5 feet "
            "(recipient_within; the scene's map refuses a contradicted "
            "statement); a Healer's Kit on an Unconscious subject at 0 Hit "
            "Points, not Stable, with the uses the kit records. The item's typed "
            "healing or stabilization and cost (C28: Potion of Healing, Bonus "
            "Action; Healer's Kit, the Utilize action, or a Bonus Action with "
            "Fast Hands as utilize_as states), refused by name while untyped"
        ),
        effects=(
            "a potion: spends its Bonus Action and one of the item, rolls the "
            "typed healing and regains it up to the effective maximum, at 0 Hit "
            "Points as Second Wind. A kit: spends the action (or Bonus Action) "
            "and one of its uses (the item's charges), the subject Stable, no "
            "check. Each item write is the holdings compare-and-swap the Turn "
            "commits by, so a retry spends none twice. Other items: refused"
        ),
        fingerprint="7d2c2c9aa53c15549b0e03cd3a1b5df3c6292af2b3c9dee365e8e593f085b025",  # noqa: E501  # pragma: allowlist secret
    ),
    Operation.ACTION_SURGE: Capability(
        Operation.ACTION_SURGE,
        CapabilityStatus.EXECUTABLE,
        inputs=(
            "the acting Fighter 2+, electing it on its own turn (outside "
            "initiative, a turn the GameMaster began), once that turn, with a "
            "use left; the binding's typed Action Surge (C28: one additional "
            "action per turn, not Magic, and its uses), refused by name while "
            "untyped"
        ),
        effects=(
            "expends one use (an absolute counter write) and lets one later "
            "action-costing operation that turn take the additional action "
            "(a second Attack action counts its attack rolls afresh). No die. "
            "Rest recovery of its uses: ``rest``"
        ),
        fingerprint="b1e47303b7439b3dcf82b76a48adf8376f6160cf0b57051fde93e63217574828",  # noqa: E501  # pragma: allowlist secret
    ),
    Operation.ESCAPE_GRAPPLE: Capability(
        Operation.ESCAPE_GRAPPLE,
        CapabilityStatus.EXECUTABLE,
        inputs=(
            "the Grappled subject (the acting character, a companion acting, or "
            "the creature the GameMaster names) and its grappler, whose recorded "
            "grapple it is; the escapee's own choice of Athletics or Acrobatics "
            "(the Sojourner's for their hero, asked and never stated; the "
            "GameMaster's otherwise); the binding's typed grapple_escape (C28), "
            "refused by name while untyped"
        ),
        effects=(
            "spends the escapee's typed action cost on its own turn; rolls its "
            "check (conditions, Exhaustion and stated source sight apply) "
            "against the grapple's recorded escape DC; on a success clears that "
            "one Grappled instance (its dependants cascade)"
        ),
        fingerprint="723db685f13271d084faca6c92e8821acbb3d9612c0f2f22404ab4ce3869d027",  # noqa: E501  # pragma: allowlist secret
    ),
    Operation.RELEASE_GRAPPLE: Capability(
        Operation.RELEASE_GRAPPLE,
        CapabilityStatus.EXECUTABLE,
        inputs=(
            "the grappler (the acting character, a companion acting, or the "
            "creature the GameMaster names) and the subject it grapples, by its "
            "recorded grapple; the binding's typed free release (C28 "
            "grapple_escape), refused by name while untyped"
        ),
        effects="clears that one Grappled instance; no action, no die",
        fingerprint="431ea69e02a8c029ec7dcc9d6040d0f058643829608443c9554a419775bea42f",  # noqa: E501  # pragma: allowlist secret
    ),
    Operation.HELP: Capability(
        Operation.HELP,
        CapabilityStatus.EXECUTABLE,
        inputs=(
            "the acting character (or the companion acting), on its own turn "
            "(outside initiative, a turn the GameMaster began), able to act; the "
            "attack option: a GameMaster creature as the enemy, stated within 5 "
            "feet, and the helper's allies (characters) as the GameMaster "
            "identifies them. The ability-check option, once its chosen-"
            "proficiency limit is typed (C28): one ally, and one of the helper's "
            "skill or tool proficiencies"
        ),
        effects=(
            "spends its action (Action Surge's too); records on the enemy an "
            "effect lasting until the start of the helper's next turn. The next "
            "weapon attack roll by a named ally against that enemy has Advantage "
            "and spends it, hit or miss; another attacker or target gets "
            "nothing. The ability-check option records it on the ally: its next "
            "check with that skill or tool has Advantage and spends it. No die"
        ),
        fingerprint="50dbefdd25ffa7399790feb99d2cc97349b02afc63625186939615c1171deb62",  # noqa: E501  # pragma: allowlist secret
    ),
    Operation.DODGE: Capability(
        Operation.DODGE,
        CapabilityStatus.EXECUTABLE,
        inputs=(
            "the acting character (or the companion acting), on its own turn, "
            "able to act and with a Speed above 0; taken with the action or as "
            "Patient Defense for Focus. Refused by name until the binding types "
            "what ends the benefits and their sight qualifier (C28)"
        ),
        effects=(
            "spends its action, or a Bonus Action, Disengage and Patient "
            "Defense's Focus; records on the dodger an effect lasting until the "
            "start of its next turn: a creature's attack roll against it has "
            "Disadvantage when the GameMaster states it sees the attacker, and "
            "its Dexterity saves have Advantage, neither while it is "
            "Incapacitated or its Speed is 0. No die"
        ),
        fingerprint="fab0b9ab86660896648f8ebfb1f21cbe875f1b6bf4fb6824ec97f571a2663c8c",  # noqa: E501  # pragma: allowlist secret
    ),
    Operation.HIDE: Capability(
        Operation.HIDE,
        CapabilityStatus.EXECUTABLE,
        inputs=(
            "the acting character (or the companion acting) on its own turn, or "
            "a creature (rolled hidden): what conceals it (Three-Quarters or "
            "Total Cover, or Heavily Obscured), the light at its space, and per "
            "enemy present its cover, distance and (a creature's senses "
            "untyped, or fog between them) whether it sees; every enemy must "
            "be unable to see it (a character's sight computed from its "
            "senses, a creature's from typed printed senses; the map refuses a "
            "contradiction); with the action or a granted Bonus Action. Refused "
            "by name until the binding types the line-of-sight qualifier, what "
            "ends it and vision (C28)"
        ),
        effects=(
            "a DC 15 Dexterity (Stealth) check; on a success the hider has the "
            "Invisible condition while hidden, with the check's total recorded "
            "as the DC to find it. Ends when it makes an attack roll (after "
            "that roll), is found, or the GameMaster attests a sound or a "
            "Verbal spell"
        ),
        fingerprint="f57163fd91529400a2d04c3005de183ee9b31737a031f81b967f3e605b722d67",  # noqa: E501  # pragma: allowlist secret
    ),
    Operation.SEARCH: Capability(
        Operation.SEARCH,
        CapabilityStatus.EXECUTABLE,
        inputs=(
            "the acting character's own Search: a Wisdom check with the skill "
            "the GameMaster judges the thing to detect calls for, and the "
            "Typical DCs band it sets; or an enemy creature seeking a hidden "
            "character, or the acting character a hidden creature; a "
            "Perception Search's sight as for a difficulty check. Refused by "
            "name until the binding types the Search check (C28) or, for a "
            "find, Hide"
        ),
        effects=(
            "the Search check's success or failure, nothing written; a "
            "seeker's Wisdom (Perception) check against the hider's recorded "
            "total (never shown as a DC), a success ending its hiding; or, "
            "noticed without looking, its Passive Perception (10 + that "
            "check's modifier, +5 or -5 for Advantage or Disadvantage; no "
            "die, no action, no Help spent)"
        ),
        fingerprint="4349af8bf3d5f13c578dc85c19295f2fd4a7dd99d0b3e73753c14ea919f96025",  # noqa: E501  # pragma: allowlist secret
    ),
    Operation.DON_DOFF: Capability(
        Operation.DON_DOFF,
        CapabilityStatus.EXECUTABLE,
        inputs=(
            "the acting character (or the companion acting) and armor or a "
            "Shield it holds: don or doff; for armor, the GameMaster's "
            "attestation of the total seconds spent on the change, outside a "
            "tracked encounter only; or abandon it. Refused by name until the "
            "binding types the times (C28 armor_don_doff)"
        ),
        effects=(
            "a Shield: worn or not at once, spending the Utilize action on its "
            "own turn in a tracked encounter. Armor: a change in progress "
            "recorded on the sheet with its attested total, carried through "
            "combat and reload; worn or not only when the total reaches the "
            "category's minutes, judged again then (one suit, one Shield). "
            "Refused while another effect keeps its own attested clock. No die"
        ),
        fingerprint="9017e7547f93f2453b67429b02ba367d2c031379a0ba3869b80d6774c50e9844",  # noqa: E501  # pragma: allowlist secret
    ),
    Operation.ITEM_GRANT: Capability(
        Operation.ITEM_GRANT,
        CapabilityStatus.EXECUTABLE,
        inputs=(
            "the GameMaster's grant of gear in play: a grant_key, a reason, the "
            "recipient (the hero or a classed companion the Turn reads) and "
            "the items (record, component, quantity, a tool's kind)"
        ),
        effects=(
            "creates the items, new and unworn, held by the recipient (a typed "
            "pack as its contents, weapons one each), and records the grant on "
            "its sheet; a grant_key already recorded refuses. Nothing held "
            "changes; no gold. No die"
        ),
        fingerprint="d906d251028d7b406e9642c3b90b2e25e689febe91fc0ea306e429711d7fcb20",  # noqa: E501  # pragma: allowlist secret
    ),
    Operation.PURCHASE: Capability(
        Operation.PURCHASE,
        CapabilityStatus.EXECUTABLE,
        inputs=(
            "a purchase in play: a purchase_key, the buyer (the hero at the "
            "Sojourner's quoted request, or a classed companion the GameMaster "
            "manages), who offers the items (the GameMaster's availability), "
            "the items, and the coins paid and the change"
        ),
        effects=(
            "at each item's table price (one typed row, whole bundles) and only "
            "when the coins paid less the change are worth exactly that by the "
            "Coin Values and the purse holds them: creates the items new and "
            "unworn, moves the coins and records the purchase once per key. "
            "No die"
        ),
        fingerprint="9022a92832058422f83745c80c41192aca009c9b4c7262b9632fd8f7482fdbe5",  # noqa: E501  # pragma: allowlist secret
    ),
    Operation.LIGHT_SOURCE: Capability(
        Operation.LIGHT_SOURCE,
        CapabilityStatus.EXECUTABLE,
        inputs=(
            "the acting character (or the companion acting) and a light source "
            "it holds: light it with a held Tinderbox (a Lamp or Lantern with "
            "no oil left, with a held flask of Oil), the GameMaster's attested "
            "total of seconds it has burned, a Hooded Lantern's hood, or a "
            "Lamp or Lantern put out. Refused by name until the binding types "
            "the gear (C28 light_emission, kindling, fuel_duration, light_mode)"
        ),
        effects=(
            "the source recorded lit with its attested time, carried through "
            "combat and reload; out at its typed duration (a Candle or Torch "
            "used up, the oil gone); a flask of Oil spent to fuel a Lamp or "
            "Lantern, the oil left kept on it; the hood's Dim Light recorded. "
            "A Bonus Action to light or hood, the Utilize action to put out, "
            "in a tracked encounter. No die"
        ),
        fingerprint="5352a9d65dd2e601d4386318358c4a1f1a4afe8af1ed2daa04570c3b5eb49918",  # noqa: E501  # pragma: allowlist secret
    ),
    Operation.THROWN_ITEM: Capability(
        Operation.THROWN_ITEM,
        CapabilityStatus.EXECUTABLE,
        inputs=(
            "the acting character (or the companion acting) taking the Attack "
            "action on its own turn, a held flask of Acid or Holy Water or a "
            "Net, the creature it is thrown at and the GameMaster's statements "
            "that the thrower sees it and how far it is; or, freeing a "
            "creature from a Net, who acts (it or a helper at the GameMaster's "
            "stated distance) on its own turn. The binding's typed C28 "
            "thrown_item_save and thrown_restraint, refused by name while "
            "untyped; destroying a Net and throws at objects refused by name"
        ),
        effects=(
            "replaces one attack of the Attack action and spends the item; "
            "the target makes its typed save against 8 + the thrower's typed "
            "ability modifier + Proficiency Bonus: on a failure the typed "
            "damage (Holy Water only at its typed creature types, the type "
            "never stated; Alchemist's Fire also starts Burning), Oil's typed "
            "coating (its extra Fire damage added to any Fire damage taken "
            "until it dries) or the Net's Restrained, a creature of its typed "
            "size or larger unaffected. Freeing: the typed action and check "
            "against the Net's typed escape DC; a success ends the Restrained"
        ),
        fingerprint="12da4ec05dc55a1e0b4e6c50ff455c52a88c9978ecebc8b38f60723890aa932d",  # noqa: E501  # pragma: allowlist secret
    ),
    Operation.GEAR_USE: Capability(
        Operation.GEAR_USE,
        CapabilityStatus.EXECUTABLE,
        inputs=(
            "the acting character (or the companion acting) and a held vial: "
            "Antitoxin drunk, or Basic Poison coating a held weapon or up to "
            "its typed number of ammunition pieces; or the GameMaster's "
            "attested total time one has lasted (Oil on a named creature "
            "too). The binding's typed C28 gear_rule facts, refused by name "
            "while untyped"
        ),
        effects=(
            "spends the vial and its typed Bonus Action in a tracked encounter; "
            "Antitoxin: Advantage on saves against the typed condition for its "
            "typed time; Basic Poison: a hit with the coated item dealing a "
            "typed damage type deals the typed extra dice, then the coating "
            "ends (or at its typed time)"
        ),
        fingerprint="220d48b87937a79ea57a86ae8840d109d1bd44171e895880a7e1f5a703a19d73",  # noqa: E501  # pragma: allowlist secret
    ),
    Operation.BURNING: Capability(
        Operation.BURNING,
        CapabilityStatus.EXECUTABLE,
        inputs=(
            "a Burning subject read for the Turn and how it is put out: its "
            "own action (on its turn), or the GameMaster's statement that its "
            "surroundings put it out. The binding's typed glossary.burning"
        ),
        effects=(
            "ends the Burning; its own action also gives it the typed "
            "condition (Prone). Burning's typed damage is rolled at the start "
            "of each of the subject's turns on its begin_turn edge"
        ),
        fingerprint="0bb7160bc415b7bc8bd712267678730f4246ca8a11f8277fdf84ff0bfa121f57",  # noqa: E501  # pragma: allowlist secret
    ),
    Operation.HAZARD: Capability(
        Operation.HAZARD,
        CapabilityStatus.EXECUTABLE,
        inputs=(
            "off the map only: the acting character (or the companion acting) "
            "and held Caltrops, Ball Bearings or Oil, with the GameMaster's "
            "stated distance of the area and, where typed, level ground; the "
            "GameMaster's statements that Oil is lit, or that a creature read "
            "for the Turn enters the area (or ends its turn in lit Oil); the "
            "attested seconds spent recovering. No square is stated: a map "
            "scene refuses before any spend until the mapper binds hazard "
            "areas. The binding's typed C28 area_hazard and burning_area"
        ),
        effects=(
            "the typed Utilize action in a tracked encounter; Oil is spent, "
            "Caltrops and Ball Bearings stay placed until recovered. An entry "
            "the first time on a turn: the typed save against the typed DC, a "
            "failure giving the typed condition or damage and Speed 0 to the "
            "typed turn edge. Lit Oil: its typed Fire damage once per turn per "
            "creature, burning to the end of the turn its typed rounds after "
            "it was lit"
        ),
        fingerprint="5e12e2819b11da31668667801fec02822f9444dc381f357217a1b0867a19ce38",  # noqa: E501  # pragma: allowlist secret
    ),
    Operation.SPECIES_TRAIT: Capability(
        Operation.SPECIES_TRAIT,
        CapabilityStatus.EXECUTABLE,
        inputs=(
            "the acting character (or the companion acting) holding the species "
            "trait, at the player's explicit direction: Draconic Flight or Large "
            "Form (from character level 5, a use left; Large Form with the "
            "GameMaster's space_for_size statement), ended at will or by the "
            "GameMaster's elapsed attestation; Adrenaline Rush (a use left); "
            "Stonecunning (a use left; its 10 minutes not ended at will); Cloud's "
            "Jaunt (a Giant Ancestry use left, with the GameMaster's "
            "jaunt_destination statement; off the map only). Starting Draconic "
            "Flight on a map scene that binds no flight geometry, or Cloud's Jaunt "
            "on any map scene, refuses before any spend. The binding's typed C28 "
            "uses, activation and cost, refused by name while any is untyped"
        ),
        effects=(
            "start: spends its Bonus Action on its own turn and one use (an "
            "absolute counter write); records the effect for its typed span (Fly "
            "Speed equal to Speed; size Large, Speed +10 feet, Advantage on "
            "Strength checks). Flight ends when the character has the "
            "Incapacitated condition. Adrenaline Rush: the Bonus Action, one use, "
            "the Dash action this turn and Temporary Hit Points equal to the "
            "Proficiency Bonus (keep-or-take asked; they don't stack). "
            "Stonecunning records its Tremorsense (no executed roll reads it). "
            "Cloud's Jaunt: the Bonus Action and one use; the GameMaster narrates "
            "where it lands. No die. Rest recovery of its uses: ``rest``"
        ),
        fingerprint="138df98b54b9007e06799b58500ab73f0f44b088a394fc13974b0f0dcc848233",  # noqa: E501  # pragma: allowlist secret
    ),
    Operation.BREATH_WEAPON: Capability(
        Operation.BREATH_WEAPON,
        CapabilityStatus.EXECUTABLE,
        inputs=(
            "the acting Dragonborn (or the companion acting) taking the Attack "
            "action on its own turn, with a use left and a recorded Draconic "
            "Ancestry; the shape the player chooses (15-foot Cone or 30-foot "
            "Line) and the creatures the GameMaster states in its area. The "
            "binding's typed C28 area save attack and uses, refused by name while "
            "untyped"
        ),
        effects=(
            "replaces one attack of the Attack action and spends one use; each "
            "creature makes its Dexterity save against 8 + Constitution modifier "
            "+ Proficiency Bonus; the damage (d10s by character level, the "
            "ancestry's type) is rolled once, halved on a success"
        ),
        fingerprint="3bc8ee931e7f557a24659ba7c9e7edcb799c4825c086ee6056c17f8a3a25194e",  # noqa: E501  # pragma: allowlist secret
    ),
    Operation.CHANNEL_DIVINITY: Capability(
        Operation.CHANNEL_DIVINITY,
        CapabilityStatus.EXECUTABLE,
        inputs=(
            "the acting Paladin (or the companion acting) at the player's explicit "
            "direction: Divine Sense start (a Channel Divinity use left) or detect "
            "while it stands, each with the GameMaster's statement of the creatures "
            "within its range; Sacred Weapon end at will; either one's elapsed time "
            "attested by the GameMaster. Sacred Weapon starts on a weapon_attack "
            "(sacred_weapon). The binding's typed C28 uses, costs and terms, "
            "refused by name while any is untyped"
        ),
        effects=(
            "Divine Sense start: its Bonus Action on its own turn and one use; a "
            "standing effect for its typed minutes, ended by the Incapacitated "
            "condition. Only the named creatures of its typed creature types are "
            "disclosed, with their type. Sacred Weapon end or elapsed: the effect "
            "ends. No die. Rest recovery of the uses: ``rest``"
        ),
        fingerprint="95911ec648ed7290fd023a599489137bc163fc65e564d3ecd68cfe79bfe3ed7e",  # noqa: E501  # pragma: allowlist secret
    ),
}

#: Explicit exclusions (unsupported capability, never coverage).
EXCLUSIONS: tuple[str, ...] = (
    # CRD Issue 15c excluded contests; ADR-015b Group 17 admits the generic
    # contest (Operation.CONTEST). Hide/Search recorded totals, passive
    # comparisons and other specific opposed forms keep their own rules.
    "opposed forms other than the generic contest (recorded totals, passive "
    "comparisons)",
    "legendary actions and other usage kinds (legendary uses, form-only, "
    "required entries)",
    "general spell and feature execution",
    # CRD Issue 15d: ``rest`` executes the typed rest benefits and refuses
    # each untyped one that would change the character.
    "general healing, untyped rest benefits and resurrection",
    # Issue #211 M2 (ADR-015b 15b-48) records the Initiative order, whose
    # turn is next and movement spent. CRD Issue 15d executes an ordinary
    # arrival joining at the start of a round (join_encounter), and #231 M1
    # the placement four spells print for the creature they create, and the
    # Figurine of Wondrous Power's for its own Giant Fly, unridden.
    "Initiative ties among characters, a character joining an encounter "
    "under way, an arrival entering mid-round, and the turn an effect "
    "prints for a creature it creates other than rolling its own Initiative, "
    "beyond Animate Objects, Find Steed, Giant Insect and Summon Dragon "
    "and the Figurine of Wondrous Power's unridden Giant Fly (a ridden one, "
    "Split, other summoned and conjured creatures, another item's or a "
    "creature's creation other than a typed Loathsome Limbs' Troll Limb, "
    "placed after its troll by end_turn); rolled stat-block Hit Points",
    "ammunition recovery after a fight (the source rule is kept, not executed)",
    # #231 M1, C23 types Halfling Luck and Heroic Inspiration only; the rest
    # stay held where they could change a roll (their contributor tables).
    "rerolls and replacements beyond Halfling Luck and Heroic Inspiration "
    "(Indomitable, Disciplined Survivor, Countercharm, Empowered and Seeking "
    "Spell, Stroke of Luck, Reliable Talent, Indomitable Might, Glibness, "
    "Luck Blade, Stone of Good Luck, Wish)",
    # Issue #211 M2b executes a GameMaster creature's Opportunity Attack on
    # the Sojourner's ordinary move; the rest of ADR-015b Group 18 follows.
    # M2b3c1 moves GameMaster creatures but refuses a move that provokes.
    # M2b3c2 offers the Sojourner's own Opportunity Attack; M2c1 their Ready
    # (an attack or a door shut) on a GameMaster creature's move.
    # #231 M1 (C27): a typed creature Reaction answering a roll executes;
    # -30: several holders on one roll, a contest and Initiative at a start
    # or join too; -31: standalone Initiative, first aid and a death save.
    "Reactions other than Opportunity Attacks and the Sojourner's Ready on "
    "a GameMaster creature's move (a GameMaster creature's Ready, readied "
    "spells, movement and other responses, spell Reactions, feature "
    "Reactions other than Berserker Retaliation and Slow Fall, and creature "
    "Reactions other than Parry chosen by the GameMaster against a melee "
    "attack roll that hits, Burst of Ingenuity on a check (first aid's and "
    "the initiative operation's among them), a contest, an Initiative roll "
    "at a start or join, a turn start's death save or a creature's save "
    "effect, each holder in range asked in turn, and a Marilith's Reactive, "
    "each where the bound release types it; Slow Fall where the Turn's "
    "other records take the mover's Reaction; Burst of Ingenuity on a "
    "fall's save; "
    "Burst of Ingenuity chosen by the GameMaster in a Turn whose move "
    "triggers a Reaction), and acting after an interrupted move in the same "
    "Turn",
    "a GameMaster creature's move that would draw an Opportunity Attack, and "
    "a creature move in a Turn that pauses for the Sojourner",
)


@dataclass(frozen=True)
class Certificate:
    """Provenance of one certified operation, recorded with its result."""

    manifest_version: str
    adapter_version: str
    operation: Operation
    package_uuid: UUID
    release_version: str
    projection_uuid: UUID
    override_set_uuid: UUID
    fingerprint: str

    def as_json(self) -> dict[str, str]:
        return {
            "manifest_version": self.manifest_version,
            "adapter_version": self.adapter_version,
            "operation": self.operation.value,
            "package_uuid": str(self.package_uuid),
            "release_version": self.release_version,
            "projection_uuid": str(self.projection_uuid),
            "override_set_uuid": str(self.override_set_uuid),
            "fingerprint": self.fingerprint,
        }


def _movement_procedure() -> tuple[tuple[str, str], ...]:
    """The movement rules a move walks by (pipeline/rpg/movement.py), once
    each; imported late because movement reads this module's refusals."""
    from afterworlds.pipeline.rpg.movement import CITATIONS

    return tuple(dict.fromkeys(CITATIONS.values()))


def _governing(
    index: AuthorityIndex, operation: Operation = Operation.FIXED_DC_CHECK
) -> Iterable[tuple[str, str]]:
    if operation is Operation.FIXED_DC_CHECK:
        yield from FIXED_DC_CHECKS
    yield from _CHECK_PROCEDURE
    yield from {
        Operation.DIFFICULTY_CHECK: (
            *_DIFFICULTY_TABLE,
            *_PERCEPTION_SIGHT_PROCEDURE,
        ),
        Operation.TOOL_CHECK: _TOOL_PROCEDURE,
        Operation.INITIATIVE: _INITIATIVE_PROCEDURE,
        Operation.WEAPON_ATTACK: (
            *_WEAPON_ATTACK_PROCEDURE,
            *_ATTACK_SIGHT_PROCEDURE,
            *_RETALIATION_PROCEDURE,
            *SAVE_PROCEDURE,
            *_ECONOMY_PROCEDURE,
            *_AMMUNITION_SUPPLIES,
            *_BLOODIED_PROCEDURE,
            *_MAGICAL_EFFECT,
            # Dark One's Blessing (#231 M1, C24): kept or taken, never
            # stacked (the feature is per-subject), the holder's own drop or
            # a bystander's; the creature routes govern it too.
            (_DAMAGE, "no_stacking_temporary"),
        ),
        # A steed's own turn reads Find Steed's placement (#231 M1, D2 a);
        # not in _TURN_PROCEDURE, which end_turn shares and which reads none.
        Operation.BEGIN_TURN: (
            *_TURN_PROCEDURE,
            *_RECOVERY_AT_ZERO,
            # Heroic Rally (#231 M1, C24): regains while Bloodied, up to
            # the Hit Point maximum (the feature is per-subject).
            *_BLOODIED_PROCEDURE,
            (_DAMAGE, "receiving_healing"),
            ("spells.find_steed", "effect"),
        ),
        # Loathsome Limbs at any turn's end (#231 M1, :mod:`.troll_limbs`):
        # a Bloodied holder's limb becomes a creature with its printed Hit
        # Points, placed after the troll in the Initiative order. The trait,
        # its uses and the Troll Limb are per-subject templates.
        Operation.END_TURN: (
            *_TURN_PROCEDURE,
            *_BLOODIED_PROCEDURE,
            ("monsters.parts_of_a_stat_block", "hit_points"),
            ("play.combat", "initiative_order"),
        ),
        Operation.DEATH_SAVING_THROW: _DEATH_SAVE_PROCEDURE,
        Operation.STABILIZE: (*_FIRST_AID_PROCEDURE, *_ECONOMY_PROCEDURE),
        Operation.CREATURE_SAVE_EFFECT: (
            *SAVE_PROCEDURE,
            (_DAMAGE, "half_damage"),
            (_DAMAGE, "damage_rolls"),
            (_DAMAGE, "multiple_targets"),
            *_WEAPON_ATTACK_PROCEDURE,
            *_ECONOMY_PROCEDURE,
            *_BLOODIED_PROCEDURE,
            # A target's Retaliation is offered only while its Reaction is
            # unspent (#231 M1, C23); creature_attack governs it already.
            ("glossary.reaction", "reaction"),
            # A bystander's Dark One's Blessing (#231 M1): never stacked.
            (_DAMAGE, "no_stacking_temporary"),
            *_MAGICAL_EFFECT,
        ),
        Operation.CREATURE_ATTACK: (
            *_CREATURE_ATTACK_PROCEDURE,
            *_WEAPON_ATTACK_PROCEDURE,
            *_ATTACK_SIGHT_PROCEDURE,
            *SAVE_PROCEDURE,
            *_ECONOMY_PROCEDURE,
            *_BLOODIED_PROCEDURE,
            *_CREATURE_TYPES,
            *_REACTION_PROCEDURE,
            # A bystander's Dark One's Blessing (#231 M1): never stacked.
            (_DAMAGE, "no_stacking_temporary"),
            *_MAGICAL_EFFECT,
        ),
        Operation.CREATURE_SPECIES: _CREATURE_TYPES[:-1],
        Operation.CONTEST: (
            *_CONTEST_PROCEDURE,
            *_ECONOMY_PROCEDURE,
            *_PERCEPTION_SIGHT_PROCEDURE,
        ),
        Operation.STABLE_RECOVERY: _RECOVERY_PROCEDURE,
        Operation.KNOCKOUT_RECOVERY: _RECOVERY_PROCEDURE,
        Operation.START_ENCOUNTER: _ENCOUNTER_PROCEDURE,
        Operation.JOIN_ENCOUNTER: _ENCOUNTER_PROCEDURE,
        Operation.END_ENCOUNTER: _ENCOUNTER_END_PROCEDURE,
        Operation.LEAVE_ENCOUNTER: _ENCOUNTER_END_PROCEDURE,
        Operation.DECLINE_REACTION: _REACTION_PROCEDURE,
        Operation.CREATURE_MOVE: (
            *_movement_procedure(),
            *_REACTION_PROCEDURE,
            *_ECONOMY_PROCEDURE,
            *_READY_PROCEDURE,
        ),
        Operation.READY: (*_READY_PROCEDURE, *_ECONOMY_PROCEDURE),
        Operation.CLOSE_DOOR: (*_READY_PROCEDURE, *_DOOR_PROCEDURE),
        Operation.RAGE: _RAGE_PROCEDURE,
        Operation.REST: _REST_PROCEDURE,
        Operation.SECOND_WIND: _HEALING_PROCEDURE,
        Operation.LAY_ON_HANDS: _HEALING_PROCEDURE,
        Operation.HEALING_ITEM: _HEALING_PROCEDURE,
        Operation.ACTION_SURGE: _SURGE_PROCEDURE,
        Operation.ESCAPE_GRAPPLE: (*GRAPPLE_RULES, *_ECONOMY_PROCEDURE),
        Operation.RELEASE_GRAPPLE: GRAPPLE_RULES,
        Operation.HELP: _HELP_PROCEDURE,
        Operation.DODGE: _DODGE_PROCEDURE,
        Operation.HIDE: _HIDE_PROCEDURE,
        Operation.SEARCH: _SEARCH_PROCEDURE,
        Operation.DON_DOFF: _DON_DOFF_PROCEDURE,
        # #231 M2 gear: the Coin Values a purchase's coins are worth by.
        Operation.PURCHASE: (
            ("equipment.coins", "coin_values"),
            # The price tables a table price is read from.
            ("equipment.adventuring_gear", "adventuring_gear_table"),
            ("equipment.adventuring_gear", "ammunition"),
            ("equipment.weapons", "weapons_table"),
            ("equipment.armor", "armor_table"),
            ("equipment.tools", "tools"),
        ),
        # #231 M2 gear: the Utilize action and the one Bonus Action it spends.
        Operation.LIGHT_SOURCE: (
            ("glossary.utilize", "utilize_action"),
            ("glossary.action", "action"),
            ("play.actions", "one_bonus_action"),
        ),
        # #231 M2 gear: one attack of the Attack action replaced by a save.
        Operation.THROWN_ITEM: (
            *SAVE_PROCEDURE,
            *_CHECK_PROCEDURE,  # a Net's escape check
            ("glossary.burning", "burning_damage"),  # Alchemist's Fire
            (_DAMAGE, "damage_rolls"),
            *_ECONOMY_PROCEDURE,
            *_BLOODIED_PROCEDURE,
            (_DAMAGE, "no_stacking_temporary"),
        ),
        # #231 M2 gear: the Bonus Action a vial spends.
        Operation.GEAR_USE: (("play.actions", "one_bonus_action"),),
        # #231 M2 gear: Burning's typed components and the action it spends.
        Operation.BURNING: (
            ("glossary.burning", "burning_damage"),
            ("glossary.burning", "self_extinguish"),
            ("glossary.burning", "ambient_extinguish"),
            *_ECONOMY_PROCEDURE,
        ),
        # #231 M2 gear: the Utilize action placing it, an entry's save and
        # damage (the items' own facts are certified per record).
        Operation.HAZARD: (
            ("glossary.utilize", "utilize_action"),
            *SAVE_PROCEDURE,
            (_DAMAGE, "damage_rolls"),
            *_ECONOMY_PROCEDURE,
            *_BLOODIED_PROCEDURE,
            (_DAMAGE, "no_stacking_temporary"),
        ),
        Operation.SPECIES_TRAIT: _SPECIES_TRAIT_PROCEDURE,
        # Divine Sense's Bonus Action on the Paladin's turn (#231 M2).
        Operation.CHANNEL_DIVINITY: (
            ("play.actions", "one_bonus_action"),
            ("play.combat", "rounds_and_turns"),
        ),
        # One attack of the Attack action replaced by an area save, damage
        # rolled once, halved on a success; magical energy.
        Operation.BREATH_WEAPON: (
            *SAVE_PROCEDURE,
            (_DAMAGE, "half_damage"),
            (_DAMAGE, "damage_rolls"),
            (_DAMAGE, "multiple_targets"),
            *_ECONOMY_PROCEDURE,
            *_BLOODIED_PROCEDURE,
            (_DAMAGE, "no_stacking_temporary"),
            *_MAGICAL_EFFECT,
        ),
    }.get(operation, ())
    if operation in _ROLL_REACTION_OPERATIONS:
        yield ("glossary.reaction", "reaction")
    if operation in _ANSWERING_OPERATIONS:
        yield from _REACTION_ANSWER
    if operation is Operation.WEAPON_ATTACK:
        for record_key in sorted(index.records):
            if record_key.startswith(_WEAPON_ATTACK_RECORD_PREFIXES):
                for c in index.records[record_key].components:
                    yield record_key, c.semantic_key
    yield from _every_component(index, CONDITION_RECORDS)


def _every_component(
    index: AuthorityIndex, record_keys: Iterable[str]
) -> Iterable[tuple[str, str]]:
    """Every component of each of *record_keys*, all governing."""
    for record_key in record_keys:
        record = index.record(record_key)
        if record is None:
            raise AdjudicationRefusal(
                RefusalKind.MISSING_AUTHORITY,
                f"governing record {record_key!r} is absent from the binding",
            )
        for c in record.components:
            yield record_key, c.semantic_key


#: A Sojourner's fall (#231 M1): an adapter-owned consequence of the mapper's
#: move (#211), executed by :mod:`.falls` under no manifest operation (no
#: GameMaster names it). Its shared rules are pinned as an operation's
#: governing set is, per branch, and each is certified where its branch first
#: reads it, before the fall's die (:func:`certify_fall`):
#:
#: * ``fall``: every rolled fall: the fall's own rule (every component of
#:   ``glossary.falling``: dice per distance, Prone on landing) and the
#:   reroll rules, since Heroic Inspiration may reroll the fall's own die
#:   (the shared dice path, even under the Ring);
#: * ``fall_damage``: a fall dealing damage (not the Ring's): what
#:   ``damage.take_damage`` reads, Relentless Rage's save at a drop to 0 (the
#:   check and save procedures, rerolls included) and the Hit Point ceiling
#:   its success obeys, and every condition record (Prone, Unconscious, any
#:   the mover has);
#: * ``slow_fall_reaction``: Slow Fall judged in a tracked encounter: the one
#:   Reaction it spends, until the start of the mover's next turn.
#:
#: Per-subject records (Slow Fall and its Monk source, the Ring, Rage,
#: Relentless Rage, Relentless Endurance) stay certified per read
#: (:func:`certify_template`).
FALL_RULES: dict[str, tuple[tuple[str, str], ...]] = {
    "fall": (
        ("play.d20_tests", "heroic_inspiration"),
        ("play.d20_tests", "rerolls"),
    ),
    "fall_damage": (
        *_CHECK_PROCEDURE,
        *SAVE_PROCEDURE,
        (_DAMAGE, "damage_rolls"),
        (_DAMAGE, "lost_first"),
        (_DAMAGE, "hit_points"),
        (_DAMAGE, "falling_unconscious"),
        (_DAMAGE, "monster_death"),
        (_DAMAGE, "massive_damage"),
        (_DAMAGE, "damage_at_0_hit_points"),
        (_DAMAGE, "stable"),
        (_DAMAGE, "order_of_application"),
        (_DAMAGE, "receiving_healing"),
        ("glossary.resistance", "halving"),
        ("glossary.vulnerability", "doubling"),
        ("glossary.immunity", "no_effect"),
    ),
    "slow_fall_reaction": (("glossary.reaction", "reaction"),),
}
_FALL_RECORDS: dict[str, tuple[str, ...]] = {
    "fall": ("glossary.falling",),
    "fall_damage": CONDITION_RECORDS,
}
#: Each :data:`FALL_RULES` set's fingerprint under the certified release.
FALL_FINGERPRINTS: dict[str, str] = {
    "fall": "5c7d8431b5529c26b01af42b7c3d6f32f8a1365990cb4a210acedef9abc39355",  # noqa: E501  # pragma: allowlist secret
    "fall_damage": "8ba7937012a3b58b47b877ec8d4964bd5b6b3701481ec94e91864a1d8a2f962c",  # noqa: E501  # pragma: allowlist secret
    "slow_fall_reaction": "91edbd558772e8b60184413fa6296cf99797d2079580ed630fa3e6e2ea74247b",  # noqa: E501  # pragma: allowlist secret
}  # fmt: skip


def fall_governing(index: AuthorityIndex, rules: str) -> Iterable[tuple[str, str]]:
    """Every component governing the fall's *rules* set."""
    yield from FALL_RULES[rules]
    yield from _every_component(index, _FALL_RECORDS.get(rules, ()))


#: The GameMaster's Heroic Inspiration award (#231 M1): a code-owned record
#: under no manifest operation (:mod:`.inspiration`; the occasion is the
#: GameMaster's latitude, so no operation names it), certified as a fall is:
#: the two shared rules it reads are pinned and certified before any effect
#: (:func:`certify_award`). The award itself (the C25 proposal types it) and
#: the limit of one, whose duplicate is lost with no one in the group lacking
#: it. The reroll it later offers is every operation's (``_CHECK_PROCEDURE``).
#: Pinned on the certified release (C25, which types the award; on C24,
#: untyped, it was ``3579333e…``).
AWARD_RULES: tuple[tuple[str, str], ...] = (
    ("play.d20_tests", "gaining_heroic_inspiration"),
    ("play.d20_tests", "only_one_heroic_inspiration"),
)
AWARD_FINGERPRINT = "e57636d00c0d1d2203f3fa048bfd3a996356a9a6aaf05a60a2ac8116850b52da"  # noqa: E501  # pragma: allowlist secret


#: The per-subject grant components the C22 and C23 consumers fold in with no other
#: hold behind them (#231 M1): per family, each source-reviewed component the
#: certified release types it on and how many facts of it that component
#: carries (pinned against the selected release in ``test_certification``).
#: Damage reads ``damage_response_grant`` on the species and held features and
#: feats; a move reads ``speed_increase`` and ``speed_grant`` on held ones. A
#: grant an override removed leaves nothing for :func:`certify_template` to
#: refuse, so the reader compares (:func:`require_grant_baseline`); a removed
#: governing input invalidates certification as a changed one does (AC5).
GRANT_BASELINE: dict[str, dict[tuple[str, str], int]] = {
    "damage_response_grant": {
        ("character_origins.dragonborn", "damage_resistance"): 10,
        ("character_origins.dwarf", "dwarven_resilience"): 1,
        ("character_origins.tiefling", "fiendish_legacy"): 3,
        ("classes.druid.circle_of_the_land.natures_ward", "natures_ward"): 4,
        ("classes.sorcerer.draconic_sorcery.elemental_affinity", "elemental_affinity"): 5,  # noqa: E501
        ("classes.warlock.fiend_patron.fiendish_resilience", "fiendish_resilience"): 12,
        ("feats.boon_of_the_night_spirit", "shadowy_form"): 1,
    },
    "speed_increase": {
        ("classes.barbarian.fast_movement", "fast_movement"): 1,
        ("classes.monk.unarmored_movement", "unarmored_movement"): 1,
        ("classes.ranger.roving", "roving"): 1,
    },
    "speed_grant": {
        ("character_origins.dragonborn", "speed"): 1,
        ("character_origins.dwarf", "speed"): 1,
        ("character_origins.elf", "elven_lineage"): 1,
        ("character_origins.elf", "speed"): 1,
        ("character_origins.gnome", "speed"): 1,
        ("character_origins.goliath", "speed"): 1,
        ("character_origins.halfling", "speed"): 1,
        ("character_origins.human", "speed"): 1,
        ("character_origins.orc", "speed"): 1,
        ("character_origins.tiefling", "speed"): 1,
        ("classes.ranger.roving", "roving"): 2,
        ("classes.rogue.thief.second_story_work", "climber"): 1,
        # C23: read for a Warlock whose sheet records choosing it.
        ("classes.warlock.eldritch_invocation_options.gift_of_the_depths", "gift_of_the_depths"): 1,  # noqa: E501
    },
}  # fmt: skip


#: A magic item's own creature (#231 M1, C27): its nested stat block, and the
#: item component whose created-creature turn places it immediately after its
#: creator (``magic-items.md``:2094), pinned against the certified release in
#: ``test_item_creature_binding``. The item record is in no governing set (it
#: is certified per read), so this pin, not the possibly overridden record,
#: binds a creature whose recorded origin is the item: with the item disabled
#: or touched by an override it is refused, never rolled (AC5). A creature
#: of this stat block with no recorded origin is no item creation and rolls
#: its printed Initiative.
ITEM_CREATURES: dict[str, tuple[str, str]] = {
    "magic_items.figurine_of_wondrous_power.giant_fly": (
        "magic_items.figurine_of_wondrous_power",
        "figurine_of_wondrous_power",
    ),
}


def grant_count(index: AuthorityIndex, record: str, component: str, family: str) -> int:
    """How many *family* facts *record*/*component* carries under *index*."""
    c = index.component(record, component)
    return sum(type(ef.fact).FAMILY.value == family for ef in c.facts) if c else 0


def require_grant_baseline(
    index: AuthorityIndex, records: Iterable[str], families: Iterable[str]
) -> None:
    """Refuse (incompatible certification) when a baseline component of any
    of *records* carries a different number of *families* facts than the
    certified release: a held grant removed (or added) by an override. A
    record outside the baseline is not read for these families, so an
    override of it (a house-ruled Rage) is left to its own reader."""
    read = set(records)
    for family in families:
        for (record, component), count in GRANT_BASELINE[family].items():
            if record in read and grant_count(index, record, component, family) != (
                count
            ):
                raise AdjudicationRefusal(
                    RefusalKind.INCOMPATIBLE_CERTIFICATION,
                    f"{record}/{component} carries a different {family} than the "
                    "release this adapter was certified against (an override "
                    "removed or added one)",
                )


def certify_template(index: AuthorityIndex, template: str) -> str:
    """The digest of a creature template's exact effective components under
    *index*, for the certificate; refuses a template an override touched.

    A template is subject-specific authority, so it is not in an operation's
    pinned shared-procedure fingerprint: each creature an operation reads is
    certified against its own binding. The adapter was certified against the
    accepted source templates; an override that supplied, replaced or
    suppressed any part of one is not that authority. The same holds for any
    other subject-specific record a result rests on, such as a class feature
    whose recorded choice decides whether a check may roll, or the source of
    a proficiency grant or Weapon Mastery choice a roll uses.
    """
    record = index.record(template)
    if record is None:
        raise AdjudicationRefusal(
            RefusalKind.MISSING_AUTHORITY, f"template {template} is absent"
        )
    if template in index.overridden or any(
        c.supplied_by_override_id is not None
        or any(f.supplied_by_override_id is not None for f in c.facts)
        for c in record.components
    ):
        raise AdjudicationRefusal(
            RefusalKind.INCOMPATIBLE_CERTIFICATION,
            f"an override changed {template}; this adapter is certified against "
            "the accepted source records only",
        )
    entries = sorted(
        [template, c.semantic_key, component_schema_id(c)] for c in record.components
    )
    encoded = json.dumps(entries, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def governing_fingerprint(
    index: AuthorityIndex, operation: Operation = Operation.FIXED_DC_CHECK
) -> str:
    """Fingerprint of every component governing *operation*."""
    return _fingerprint(index, _governing(index, operation))


def _fingerprint(index: AuthorityIndex, governing: Iterable[tuple[str, str]]) -> str:
    entries = []
    for record_key, component_key in governing:
        component = index.component(record_key, component_key)
        if component is None:
            raise AdjudicationRefusal(
                RefusalKind.MISSING_AUTHORITY,
                f"governing component {record_key}/{component_key} is absent "
                "from the binding",
            )
        entries.append([record_key, component_key, component_schema_id(component)])
    encoded = json.dumps(sorted(entries), separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def certify(operation: Operation, index: AuthorityIndex) -> Certificate:
    """The operation's certificate under *index*, or a typed refusal."""
    capability = MANIFEST[operation]
    if capability.status is CapabilityStatus.HELD:
        raise AdjudicationRefusal(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{operation.value} is not executable in adapter {ADAPTER_VERSION}; "
            f"it waits on {capability.held_by}",
        )
    binding = index.binding
    _require_release(index, operation.value)
    fingerprint = governing_fingerprint(index, operation)
    if fingerprint != capability.fingerprint:
        raise AdjudicationRefusal(
            RefusalKind.INCOMPATIBLE_CERTIFICATION,
            f"{operation.value}: the binding's governing authority differs from "
            "the authority this adapter was certified against (an override "
            "changed a governing component)",
        )
    return Certificate(
        manifest_version=MANIFEST_VERSION,
        adapter_version=ADAPTER_VERSION,
        operation=operation,
        package_uuid=binding.package_uuid,
        release_version=binding.release_version,
        projection_uuid=binding.mechanical_projection_uuid,
        override_set_uuid=binding.override_set_uuid,
        fingerprint=fingerprint,
    )


def _require_release(index: AuthorityIndex, what: str) -> None:
    """Refuse a binding on another release than the certified one."""
    b = index.binding
    if (b.package_uuid, b.release_version, b.mechanical_projection_uuid) != (
        CERTIFIED_RELEASE
    ):
        raise AdjudicationRefusal(
            RefusalKind.INCOMPATIBLE_CERTIFICATION,
            f"{what} is certified for release {CERTIFIED_RELEASE[1]} "
            f"projection {CERTIFIED_RELEASE[2]}, not {b.release_version} "
            f"projection {b.mechanical_projection_uuid}",
        )


def certify_fall(index: AuthorityIndex, rules: str) -> dict[str, str]:
    """The provenance of a fall's *rules* set (:data:`FALL_RULES`) under
    *index*, for the fall's record, or a typed refusal: another release, an
    absent governing component, or one an override changed."""
    return _certify_pinned(
        index,
        f"a fall's {rules} rules",
        rules,
        fall_governing(index, rules),
        FALL_FINGERPRINTS[rules],
    )


def certify_award(index: AuthorityIndex) -> dict[str, str]:
    """The provenance of the GameMaster's Heroic Inspiration award's rules
    (:data:`AWARD_RULES`) under *index*, or a typed refusal: another release,
    an absent rule, or one an override changed. Whether the release types
    the award is the reader's to check after this."""
    return _certify_pinned(
        index,
        "the GameMaster's Heroic Inspiration award rules",
        "heroic_inspiration_award",
        AWARD_RULES,
        AWARD_FINGERPRINT,
    )


#: #231 M2 P1-04: a grapple's rules (:mod:`.grapple`). The Unarmed Strike's
#: Grapple or Shove, a ``weapon_attack``, certifies them as this pinned set
#: (:func:`certify_grapple`), so ``weapon_attack``'s own fingerprint stays
#: put; escaping or releasing a grapple governs them as an operation does.
GRAPPLE_RULES: tuple[tuple[str, str], ...] = (
    ("glossary.unarmed_strike", "definition"),
    ("glossary.unarmed_strike", "effect_choice"),
    ("glossary.unarmed_strike", "grapple_option"),
    ("glossary.unarmed_strike", "shove_option"),
    ("glossary.grappling", "grapple_basis"),
    ("glossary.grappling", "one_grapple_per_hand"),
    ("glossary.grappling", "ending_a_grapple"),
    ("glossary.grappling", "grappled_condition"),
)
GRAPPLE_FINGERPRINT = "6081275bdb25e9092f3ba14ef5a98de5eebff069d651874dc06821abc2d01f71"  # noqa: E501  # pragma: allowlist secret


def certify_grapple(index: AuthorityIndex) -> dict[str, str]:
    """The provenance of :data:`GRAPPLE_RULES` under *index*, for a Grapple's
    or Shove's record, or a typed refusal (another release, an absent rule,
    or one an override changed)."""
    return _certify_pinned(
        index, "the grapple rules", "grapple", GRAPPLE_RULES, GRAPPLE_FINGERPRINT
    )


#: #231 M2 (#267): a Sojourner's flight on the map (:mod:`.flight`). The
#: Sojourner's own move is no manifest operation, and ``creature_move`` pins
#: a GameMaster creature's walk alone, so a flight certifies this pinned set
#: where it is consumed (priced, or fallen from): the walking procedure it
#: rides on (:data:`.movement.CITATIONS`, the move's fingerprint) and every
#: component of the three flight records (Flying, Fly Speed, Hover).
#: Pinned on C29 (``.claude-pr/m2-hero/flightcert/``); holds on C30 and C31.
FLIGHT_RECORDS: tuple[str, ...] = (
    "glossary.flying",
    "glossary.fly_speed",
    "glossary.hover",
)
FLIGHT_FINGERPRINT = "5c9e7804fe1039a86bfdbffee2d1913fb8ec308bf2abcba3caa1697743f04e1b"  # noqa: E501  # pragma: allowlist secret


def flight_governing(index: AuthorityIndex) -> Iterable[tuple[str, str]]:
    """Every component governing a Sojourner's flight."""
    yield from _movement_procedure()
    yield from _every_component(index, FLIGHT_RECORDS)


def certify_flight(index: AuthorityIndex) -> dict[str, str]:
    """The provenance of a flight's rules under *index*, or a typed refusal
    (another release, an absent rule, or one an override changed)."""
    return _certify_pinned(
        index, "a flight's rules", "flight", flight_governing(index), FLIGHT_FINGERPRINT
    )


def _certify_pinned(
    index: AuthorityIndex,
    what: str,
    rules: str,
    governing: Iterable[tuple[str, str]],
    pin: str,
) -> dict[str, str]:
    """A pinned set outside :data:`MANIFEST`, certified as an operation's
    governing set is; its provenance names *rules*."""
    _require_release(index, what)
    fingerprint = _fingerprint(index, governing)
    if fingerprint != pin:
        raise AdjudicationRefusal(
            RefusalKind.INCOMPATIBLE_CERTIFICATION,
            f"{what} differ from the authority this adapter was "
            "certified against (an override changed a governing component)",
        )
    b = index.binding
    return {
        "manifest_version": MANIFEST_VERSION,
        "adapter_version": ADAPTER_VERSION,
        "rules": rules,
        "package_uuid": str(b.package_uuid),
        "release_version": b.release_version,
        "projection_uuid": str(b.mechanical_projection_uuid),
        "override_set_uuid": str(b.override_set_uuid),
        "fingerprint": fingerprint,
    }
