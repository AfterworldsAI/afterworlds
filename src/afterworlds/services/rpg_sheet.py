"""RPG sheet revision after setup -- the advancement and repair owner of
CRD Issue 15d, acceptance criterion 2.

Setup creates a character through ``rpg_setup``; this is the path that
changes one afterwards (a level gained, a maximum or its evidence repaired).
Persistent state stays with the CRD Issue 2b character service: this module
judges the revision's legality under the sheet's own current binding and
then calls it. A refused revision writes nothing, so the last valid state and
its revision stand. Callers own the transaction.

The player's surface (``api/routes/rpg_sheet.py``) is :func:`review` and
:func:`repair`. A repair takes only the evidence a sheet does not record yet;
the maximum is computed here. Besides the Hit Points, only proficiencies and
training change through it: what the sheet's own sources determine (a lost
source restored, a missing fixed grant added), a pick the player names from
the legal picks of a choice not fully made, and a grant no held source
entitles that the player names for removal. Nothing is chosen or removed
for the player. With no Hit Point evidence recorded or offered, a repair
changes grants only. :func:`revise_character` replaces a whole state and stays
internal: it judges Hit Points, and lets no revision add a proficiency or
training failure the sheet did not carry, so it is never handed a player's
sheet. A repair also puts right what the sheet's sources determine about its
proficiencies and training (:func:`proficiency_legality.repaired`).

A multiclass sheet stored with no ``level_history`` (#231 AC2) records it
through the same repair, first: the review asks only for the order (each
held class, once per level) and offers nothing the order decides; the
player's order is checked against the held class levels and any recorded
Hit Point evidence, never inferred, and once recorded is kept as recorded.
Recording it is judged against the stored sheet under that order, so it
reveals the sheet's faults (named on the next review) without being refused
for them. A single-class sheet with no history cannot gain a level either;
its only possible order (its level count of its class) is offered, and the
player records it the same way. An order is recorded alone or with Hit Point
evidence, never with picks or removals.

A Cleric's or Druid's Order role and its class-list cantrips
(:mod:`~afterworlds.pipeline.rpg.order_roles`, #231 AC2) follow the same
rules: the review names a missing or invalid role, or a class cantrip off the
class's list, and offers the lawful picks; the repair makes only the picks
the player names; and every revision, repair and level gain is refused only
for an Order fault the stored sheet did not already carry.

A class past its subclass level that records none is named on the review,
which offers every subclass the binding states for it, with any standing
preference the pick newly brings (Heroic Warrior's); the repair records only
the player's pick, then puts right what it determines (a Hit Point increase,
a Speed) and names what its features leave unrecorded (#231 AC2).

A repair whose corrected maximum a recorded reduction would leave at 0 or
less is not the player's to finish (Owner ruling of 2026-12-07): confirming it
records a held correction, and the GameMaster verifies the reduction in the
story's next Turn (:func:`held_correction`, :func:`settled_state`,
:func:`settle`). When what the story has established verifies nothing, the
GameMaster defers: the sheet stands, the hold is released, and the player may
ask again. Every event is appended to ``rpg_sheet_corrections``.

Advancement (the source's only rule, ``character-creation.md`` "Level
Advancement"): the GameMaster awards Experience Points in a delivered Turn
(:func:`award_experience`), and when their total reaches the bound Character
Advancement table's next number the player may gain a level
(:func:`advance`), one per confirmed request, in a class the sheet holds or,
qualifying under the bound Multiclassing prerequisite, a first level in a
new one, at a class level :mod:`~afterworlds.pipeline.rpg.advancement` admits,
with
its Hit Point Die rolled by the server or, under ``player_rolls``, by the
player against a stored request (:class:`DieRequest`). All are appended to
``rpg_sheet_advancements``. Why a level cannot be gained now
is :func:`advancement_blockers`.
"""

from __future__ import annotations

import contextlib
import json
from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Any, Literal, get_args
from uuid import UUID, uuid4

import sqlalchemy as sa
from sqlalchemy.orm import Session

from afterworlds.ingestion.mechanical.representation import RecordKind, Skill
from afterworlds.models.dnd5e_state import (
    DeathState,
    Dnd5eCharacterState,
    HitPointGain,
    SkillGrant,
    SkillSpecialization,
)
from afterworlds.models.enums import DiceHandling
from afterworlds.persistence.crud.session_state import get_rpg_session_state_by_story
from afterworlds.persistence.orm.dnd5e_state import (
    RpgSheetAdvancementORM,
    RpgSheetCorrectionORM,
    RpgXpSettlementCreatureORM,
    RpgXpSettlementORM,
    RpgXpShareORM,
)
from afterworlds.pipeline.rpg import (
    advancement,
    armor_class_legality,
    encounter_rewards,
    feat_legality,
    feature_options,
    fighting_style,
    mastery_legality,
    open_maximum,
    order_roles,
    proficiency_legality,
    sheet_legality,
    trait_legality,
)
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal
from afterworlds.pipeline.rpg.dice import DiceService
from afterworlds.services.dnd5e_state import service as character_service
from afterworlds.services.dnd5e_state import validation
from afterworlds.services.dnd5e_state.authority import (
    AuthorityIndex,
    authority_index,
    require_current,
)
from afterworlds.services.dnd5e_state.errors import (
    AffectedEventsPendingError,
    FailureCode,
    InvalidStateError,
    StaleRevisionError,
    StateFailure,
    SubjectNotFoundError,
)
from afterworlds.services.dnd5e_state.shared_changes import blocking_events
from afterworlds.services.dnd5e_state.store import StoredCharacter

__all__ = [
    "REDUCTION_TIMINGS",
    "UNRESOLVED",
    "CorrectionRuling",
    "DieRequest",
    "EvidenceAsk",
    "ExperienceAward",
    "HeldCorrection",
    "LevelGain",
    "LevelOffer",
    "OrderAsk",
    "ReductionTiming",
    "RepairProposal",
    "SheetReview",
    "advance",
    "advancement_blockers",
    "award_experience",
    "held_correction",
    "hit_point_problems",
    "order_ask",
    "repair",
    "review",
    "revise_character",
    "heroic_preference_offered",
    "set_base_armor_class",
    "set_heroic_inspiration_preference",
    "set_primal_strength",
    "settle",
    "settled_state",
    "turn_ruling",
]

#: What the GameMaster finds about the reduction a held correction rests on
#: (Owner ruling of 2026-12-07). Never the player's to choose.
ReductionTiming = Literal["expired", "active_same_round", "active_later_round"]
REDUCTION_TIMINGS: tuple[str, ...] = get_args(ReductionTiming)
#: The GameMaster's deferral: what the story has established verifies no
#: timing. Kept out of ``ReductionTiming`` so it can never reach
#: :func:`settled_state`, whose remaining branch is death.
UNRESOLVED: Literal["unresolved"] = "unresolved"


def hit_point_problems(
    session: Session, sheet_id: UUID, *, now: str
) -> tuple[StateFailure, ...]:
    """What stands between the stored sheet and a validated Hit Point
    maximum: the mismatch, or the evidence or authority still needed. Asked
    before an advancement or repair; ordinary turns do not depend on it."""
    stored = character_service.read_character(session, sheet_id)
    require_current(session, stored.binding, now=now)
    index = authority_index(session, stored.binding, now=now)
    return sheet_legality.hit_point_failures(index, stored.state)


def _judge_revision(
    index: AuthorityIndex, stored: Dnd5eCharacterState, state: Dnd5eCharacterState
) -> None:
    if (
        stored.level_history is None
        and state.level_history is not None
        and len(state.level_history) == sum(c.level for c in stored.classes or ())
    ):
        # The level order recorded now (#231 AC2) reveals what the sheet
        # already was under it: the revision is judged against that, so the
        # order adds no failure of its own and the rest is judged as ever.
        stored = stored.model_copy(update={"level_history": state.level_history})
    failures = (
        sheet_legality.revision_failures(index, stored, state)
        + proficiency_legality.revision_failures(index, stored, state)
        + armor_class_legality.revision_failures(index, stored, state)
        + trait_legality.revision_failures(index, stored, state)
        + sheet_legality.derived_revision_failures(index, stored, state)
        + advancement.eligibility_revision_failures(index, stored, state)
        + order_roles.revision_failures(index, stored, state)
        + mastery_legality.revision_failures(index, stored, state)
        + fighting_style.revision_failures(index, stored, state)
        + feat_legality.revision_failures(index, stored, state)
    )
    if failures:
        raise InvalidStateError(failures)


def revise_character(
    session: Session,
    sheet_id: UUID,
    state: Dnd5eCharacterState,
    *,
    expected_revision: int,
    now: str,
) -> StoredCharacter:
    """Replace a character's state when the revision is legal, by CAS."""
    stored = character_service.read_character(session, sheet_id)
    require_current(session, stored.binding, now=now)
    index = authority_index(session, stored.binding, now=now)
    _judge_revision(index, stored.state, state)
    return character_service.update_character(
        session, sheet_id, state, expected_revision=expected_revision, now=now
    )


# ---------------------------------------------------------------------------
# The player's surface
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class EvidenceAsk:
    """The evidence one level needs on a sheet that records none."""

    level: int
    class_record_key: str
    #: ``None`` for the level that takes the class's level 1 amount.
    die: str | None
    #: Whether the bound rules permit the fixed value instead of a roll.
    fixed_allowed: bool


@dataclass(frozen=True)
class OrderAsk:
    """A class the sheet holds, and how many of its levels the player's
    recorded level order must name (#231 AC2, a legacy multiclass sheet)."""

    class_record_key: str
    levels: int


@dataclass(frozen=True)
class RepairProposal:
    """What a repair would change. Nothing else on the sheet moves."""

    maximum_from: int
    maximum_to: int
    current_from: int
    current_to: int
    #: The recorded reduction of the maximum (0 when none). A repair the
    #: player finishes never changes it; current Hit Points are capped at
    #: ``maximum_to`` less this.
    maximum_reduction: int
    #: The reduction would leave the corrected maximum at 0 or less, so the
    #: repair is the GameMaster's to finish: confirming records a held
    #: correction and changes nothing. ``current_to`` is then
    #: ``current_from``; what becomes of the character is not known yet.
    held: bool = False
    #: Proficiencies and training put right: from the sheet's own sources (a
    #: lost source restored, a missing fixed grant added), and the player's
    #: own picks and named removals. Never with a held correction, which
    #: writes no field.
    grants: tuple[str, ...] = ()
    #: A pick another source already gives (Owner option A): legal, both
    #: kept, counted once. Shown before the player confirms.
    warnings: tuple[str, ...] = ()
    #: What a picked subclass's gained features have the character choose
    #: or learn that the sheet does not record yet: named, never recorded
    #: (:data:`advancement.UNRECORDED_ACQUISITIONS`).
    unrecorded: tuple[str, ...] = ()


@dataclass(frozen=True)
class HeldCorrection:
    """A confirmed repair waiting for the GameMaster to verify the recorded
    reduction of the Hit Point maximum."""

    story_id: UUID
    sheet_id: UUID
    #: The sheet revision the player reviewed; the settlement writes over it.
    revision: int
    #: The stored state with the player's evidence recorded, nothing else moved.
    state: Dnd5eCharacterState
    #: The maximum the build states.
    maximum: int
    reduction: int


@dataclass(frozen=True)
class CorrectionRuling:
    """The GameMaster's determination for a held correction, as the Turn
    that asked for it carries it to its delivery."""

    held: HeldCorrection
    timing: ReductionTiming | Literal["unresolved"]
    #: What the GameMaster relied on. Kept with the event; on no player surface.
    basis: str
    #: The tracked encounter's round when asked, or ``None`` outside one.
    encounter_round: int | None


@dataclass(frozen=True)
class LevelOffer:
    """The next level in one class the character holds, or (``class_level``
    1) a first level in another class, and how its Hit Points may be gained;
    or, with ``refusal``, why it cannot be gained here."""

    class_record_key: str
    #: The level the character would reach in this class.
    class_level: int
    die: str | None
    #: The bound rules permit the fixed value instead of a roll.
    fixed_allowed: bool
    #: Who rolls the Hit Point Die: the server under ``ai_rolls``; under
    #: ``player_rolls`` the player, against a stored request (:class:`DieRequest`).
    rolled_by: Literal["server", "player"]
    refusal: str | None = None
    #: How many kinds of weapon the level's Weapon Mastery has the player
    #: choose (``None``: none), and every kind it admits, by record key.
    weapon_mastery_count: int | None = None
    weapon_mastery_options: tuple[str, ...] = ()
    #: The level's subclass choice (record keys; empty: none).
    subclass_options: tuple[str, ...] = ()
    #: Primal Knowledge's skills the character is not proficient in yet;
    #: with none, the earlier choices' picks that may move to it (Owner ruling).
    primal_knowledge_options: tuple[SkillGrant, ...] = ()
    primal_knowledge_exchanges: tuple[proficiency_legality.Exchange, ...] = ()
    #: With neither: one of these narrower domains of proficient skills, or
    #: forgoing the choice (Owner ruling C).
    primal_knowledge_fallback: bool = False
    primal_knowledge_specialize: tuple[SkillSpecialization, ...] = ()
    #: The skills whose hidden checks the player may set to Strength with
    #: the level (#231 Owner ruling on hidden checks), sent as
    #: ``primal_strength``; none chosen keeps each skill's usual ability.
    primal_strength_options: tuple[Skill, ...] = ()
    #: The level first gains Heroic Warrior's Heroic Inspiration: its standing
    #: hidden-roll preference, sent as ``heroic_inspiration_hidden_reroll``;
    #: unset saves it (#231).
    heroic_inspiration_preference_offered: bool = False
    #: The level gains Heroic Warrior: its standing hidden-turn preference,
    #: sent as ``heroic_warrior_hidden_turn``; unset gains it (#231).
    heroic_warrior_preference_offered: bool = False
    #: The level gains Uncanny Metabolism: its standing hidden-Initiative
    #: preference, sent as ``uncanny_metabolism_hidden_initiative``; unset
    #: saves it for later (#231 M2).
    uncanny_metabolism_preference_offered: bool = False
    #: The level gains Tactical Mind: its standing hidden failed-check
    #: preference, sent as ``tactical_mind_hidden_fail``; unset keeps Second
    #: Wind (#231 M2).
    tactical_mind_preference_offered: bool = False
    #: Fighting Style feats the level may take, sent as ``fighting_style``
    #: (optional: unmade, the sheet asks afterwards); and the feat a Fighter
    #: level would replace (``None``: a style the level newly brings).
    fighting_style_options: tuple[str, ...] = ()
    fighting_style_replacing: str | None = None
    #: What the level newly leaves to choose that the sheet's revision gate
    #: requires made with it (#231 M2): a further Weapon Mastery kind
    #: (Barbarian and Fighter 4), Deft Explorer's Expertise (Ranger 2). Each
    #: option's key is sent in ``choose``, as the sheet repair takes it.
    gain_choices: tuple[mastery_legality.Choice, ...] = ()


#: The picks of :class:`advancement.LevelPicks`, as stored and returned.
_PICKS = (
    "subclass",
    "primal_knowledge",
    "relinquish",
    "replacement",
    "chain",
    "specialize",
    "domain",
    "forgo",
    "primal_strength",
    "heroic_inspiration_hidden_reroll",
    "heroic_warrior_hidden_turn",
    "uncanny_metabolism_hidden_initiative",
    "tactical_mind_hidden_fail",
    "fighting_style",
)
#: Removal keys :mod:`trait_legality` owns (``trait_legality.key``).
_TRAIT_KEYS = tuple(f"{name}:" for name in trait_legality.FIELDS)
#: Any Hit Point evidence: what a level's picks record does not depend on it.
FIXED_GAIN = HitPointGain(method="fixed")


@dataclass(frozen=True)
class DieRequest:
    """The player's committed request to roll their own Hit Point Die for
    the next level (``player_rolls``), stored as a ``pending`` event before
    any result exists. Open until that level is gained with a result: while
    open, no other class or method is accepted and no second request is
    made, so a result cannot be swapped for the fixed value or asked again."""

    class_record_key: str
    class_level: int
    #: The character level the result is for.
    level: int
    die: str
    #: The ``pending`` event's own id: tells this request from a later one
    #: for the same class, level and die. Not part of the stored payload.
    event_id: str
    #: The Weapon Mastery kinds chosen with the request, gained with its result.
    weapon_mastery: tuple[str, ...] = ()
    #: The subclass and Primal Knowledge picks made with the request (keys
    #: the offer gave), gained with its result.
    subclass: str | None = None
    primal_knowledge: str | None = None
    relinquish: str | None = None
    replacement: str | None = None
    chain: tuple[str, ...] = ()
    specialize: str | None = None
    domain: str | None = None
    forgo: bool = False
    primal_strength: tuple[str, ...] = ()
    heroic_inspiration_hidden_reroll: str | None = None
    heroic_warrior_hidden_turn: str | None = None
    uncanny_metabolism_hidden_initiative: str | None = None
    tactical_mind_hidden_fail: str | None = None
    fighting_style: str | None = None
    #: The ``gain_choices`` keys chosen with the request, gained with its result.
    choose: tuple[str, ...] = ()
    #: What those picks record, in words, as reviewed when the request was made.
    grants: tuple[str, ...] = ()


@dataclass(frozen=True)
class LevelGain:
    """What a gained level changes (``confirm`` false: would change)."""

    class_record_key: str
    #: The character level reached.
    level: int
    class_level: int
    method: Literal["fixed", "rolled"]
    #: The die result (the server's, or the player's against their request);
    #: ``None`` for the fixed value, and for a roll not yet made (a preview
    #: never rolls, and a committed request waits for the player's result).
    roll: int | None
    maximum_from: int
    #: ``None`` in a preview of a roll: it depends on the die.
    maximum_to: int | None
    #: Current Hit Points, which gaining a level does not move.
    current_hp: int
    #: The Weapon Mastery kinds chosen with the level, if it takes any.
    weapon_mastery: tuple[str, ...] = ()
    #: The subclass and Primal Knowledge picks, as sent, and what they
    #: record, in words: every skill chosen or moved, with its source.
    subclass: str | None = None
    primal_knowledge: str | None = None
    relinquish: str | None = None
    replacement: str | None = None
    chain: tuple[str, ...] = ()
    specialize: str | None = None
    domain: str | None = None
    forgo: bool = False
    primal_strength: tuple[str, ...] = ()
    heroic_inspiration_hidden_reroll: str | None = None
    heroic_warrior_hidden_turn: str | None = None
    uncanny_metabolism_hidden_initiative: str | None = None
    tactical_mind_hidden_fail: str | None = None
    #: The Fighting Style feat chosen with the level (new, or replacing).
    fighting_style: str | None = None
    #: The offer's ``gain_choices`` keys chosen with the level.
    choose: tuple[str, ...] = ()
    grants: tuple[str, ...] = ()


@dataclass(frozen=True)
class ExperienceAward:
    """The GameMaster's award of Experience Points, as a Turn carries it to
    its delivery. Never the player's."""

    #: The character's Experience Points: a challenge award's amount, or the
    #: character's share of a settlement (0 when not among its helpers).
    amount: int
    #: Why, in the GameMaster's words. Kept with the event.
    reason: str
    #: An encounter's creature rewards, pooled and shared (CRD Issue 15d,
    #: #231 policy B); ``None`` for a challenge award.
    settlement: encounter_rewards.EncounterSettlement | None = None
    #: #231 M2 (A-28): each open companion among the settlement's character
    #: helpers, with the sheet revision the Turn read; its share is credited
    #: by compare-and-swap on that revision.
    companions: tuple[tuple[UUID, int], ...] = ()


@dataclass(frozen=True)
class SheetReview:
    stored: StoredCharacter
    #: Why the stored maximum is illegal or not established; empty when legal.
    problems: tuple[StateFailure, ...]
    #: Evidence to supply, when the sheet records none and the rules are stated.
    asks: tuple[EvidenceAsk, ...]
    #: The repair the recorded evidence already determines, if any.
    proposal: RepairProposal | None
    #: Why no level can be gained now (player-facing sentences).
    advancement_blockers: tuple[str, ...]
    #: A confirmed repair is waiting for the GameMaster; none other is offered.
    correction_held: bool = False
    #: The Experience Points that reach the next level, from the bound table;
    #: ``None`` with no table or at its last level.
    next_level_at: int | None = None
    #: The level the Experience Point total reaches under the bound table.
    reached_level: int | None = None
    #: One offer per class held, then one per other class of the binding,
    #: when a level can be gained.
    offers: tuple[LevelOffer, ...] = ()
    #: The player's open Hit Point Die request, awaiting its result.
    die_request: DieRequest | None = None
    #: Why the recorded proficiencies and training are not the ones the
    #: sheet's sources state (``proficiency_legality``), then why the recorded
    #: base AC is not one the character has (``armor_class_legality``), then
    #: why a recorded Speed or damage response is not (``trait_legality``); empty
    #: when they are. They do not block a level: a sheet is never refused for
    #: what it was.
    grant_problems: tuple[StateFailure, ...] = ()
    #: After the repair the sources determine: the choices still to make,
    #: with their legal picks, and the recorded grants no held source
    #: entitles, with the evidence that would establish each.
    choices: tuple[proficiency_legality.OpenChoice, ...] = ()
    findings: tuple[proficiency_legality.Finding, ...] = ()
    #: Recorded picks another source also gives: legal, counted once.
    overlaps: tuple[str, ...] = ()
    #: Recorded Speeds and damage responses that are not standing grants of
    #: a held source, or that conflict (``trait_legality``): the player keeps
    #: or removes each (repair ``remove`` by ``trait_legality.key``).
    trait_findings: tuple[trait_legality.TraitFinding, ...] = ()
    #: Origin choices a species' Speed or damage resistance depends on that
    #: the sheet does not record: the player picks one (repair ``choose`` by
    #: ``trait_legality.choice_key``).
    origin_choices: tuple[trait_legality.OriginChoice, ...] = ()
    #: A Divine/Primal Order role recorded wrongly or not at all, and class
    #: cantrips off the class's bound list (``order_roles``): the player
    #: picks one option of each (repair ``choose`` by its key).
    order_choices: tuple[order_roles.Choice, ...] = ()
    #: Weapon Mastery kinds still to choose (repair ``choose``) and recorded
    #: kinds to remove (repair ``remove``), by ``mastery_legality`` key.
    mastery_choices: tuple[mastery_legality.Choice, ...] = ()
    mastery_findings: tuple[mastery_legality.Finding, ...] = ()
    #: A gained Fighting Style's feat or option still to choose (repair
    #: ``choose``) and its recorded entries to remove (repair ``remove``), by
    #: ``fighting_style`` key.
    style_choices: tuple[fighting_style.Choice, ...] = ()
    style_findings: tuple[fighting_style.Finding, ...] = ()
    #: A feat or ability score increase a held source gives and the sheet
    #: omits (repair ``choose``), and a recorded feat or increase to remove
    #: (repair ``remove``), by ``feat_legality`` key.
    build_choices: tuple[mastery_legality.Choice, ...] = ()
    build_findings: tuple[mastery_legality.Finding, ...] = ()
    #: A gained feature's standing option still to choose (Hunter's Prey;
    #: repair ``choose`` by ``feature_options`` key).
    option_choices: tuple[mastery_legality.Choice, ...] = ()
    #: Recorded subclasses not gained yet or not the class's: the player
    #: removes each (repair ``remove`` by ``SubclassFinding.key``) or keeps it.
    subclass_findings: tuple[advancement.SubclassFinding, ...] = ()
    #: Classes past their subclass level recording none: the player picks
    #: one subclass each, and any standing preference it brings, in one
    #: repair (``choose`` by ``SubclassOption.key`` / ``preference_key``).
    subclass_choices: tuple[advancement.SubclassChoice, ...] = ()
    #: Primal Knowledge's choice is open and every skill it offers is held:
    #: the earlier choices' picks that may move to it (Owner ruling).
    exchanges: tuple[proficiency_legality.Exchange, ...] = ()
    #: With no exchange either (Owner ruling C): the narrower domains of
    #: proficient skills offered, forgoing being offered beside them; ``None``
    #: when not offered. ``fallback_blocked``: why the sheet's evidence must
    #: be completed first.
    specialize: tuple[SkillSpecialization, ...] | None = None
    fallback_blocked: str | None = None
    #: Primal Knowledge's standing hidden-check preference: the skills it may
    #: set to Strength (empty when the feature is not gained); the sheet's
    #: ``primal_strength_skills`` are those set.
    primal_strength_options: tuple[Skill, ...] = ()
    #: The base AC calculations the player may record (Only One Base AC),
    #: empty with no alternative; the ordinary base alone when the recorded
    #: choice fails (its repair, :func:`armor_class_legality.choices`). The
    #: sheet's ``base_armor_class`` is the one recorded
    #: (:func:`validation.base_armor_class_choice`).
    base_armor_class_options: tuple[validation.BaseArmorClassChoice, ...] = ()
    #: Heroic Inspiration's hidden-roll preference, offered to a character
    #: that got Heroic Inspiration from the GameMaster and was never offered
    #: it at gain (:func:`heroic_preference_offered`).
    heroic_preference_offered: bool = False
    #: The feats whose pick here opens a hidden-roll preference the pick
    #: carries (:func:`validation.feat_preference_offers`, #231 M2).
    feat_preference_offers: tuple[str, ...] = ()
    #: A sheet recording no level order: the classes and levels the order
    #: must name (the repair's ``level_order``). For a multiclass sheet
    #: nothing judged by the order is offered until it is recorded.
    order_ask: tuple[OrderAsk, ...] = ()


def order_ask(state: Dnd5eCharacterState) -> tuple[OrderAsk, ...]:
    """What a sheet with no ``level_history`` must record before it gains a
    level (``_blocking`` reads the history). For a multiclass sheet, which
    class each character level was gained in decides the initial class, its
    level-1 grants and Hit Points, and when each feature was gained
    (``character-creation.md`` "Multiclassing"); the player records it. One
    class has a single possible order, its level count of that class, and
    the same repair records it on the player's confirmation."""
    if state.level_history is not None:
        return ()
    return tuple(OrderAsk(c.class_record_key, c.level) for c in state.classes or ())


def _order_unknown(state: Dnd5eCharacterState) -> bool:
    """A multiclass sheet with no recorded order: its initial class, and so
    everything judged by it, is unknown until the player records it."""
    return state.level_history is None and len(state.classes or ()) > 1


def _require_order(state: Dnd5eCharacterState) -> None:
    """Refuse, with nothing written, a sheet change judged by a level order
    the sheet does not record (its review asks for it first)."""
    if _order_unknown(state):
        raise InvalidStateError(
            (
                StateFailure(
                    FailureCode.MISSING_STATE,
                    "level_history",
                    "record the order this character's levels were gained "
                    "first; the sheet is checked by it",
                ),
            )
        )


def _fail_order(detail: str) -> InvalidStateError:
    return InvalidStateError(
        (StateFailure(FailureCode.INCONSISTENT, "level_history", detail),)
    )


def _ordered(
    stored: Dnd5eCharacterState, order: tuple[str, ...]
) -> Dnd5eCharacterState:
    """*stored* with the player's recorded level *order*. Only a sheet that
    records none takes one, and the order names each held class exactly as
    many times as its level; recorded Hit Point evidence, one gain per
    level, must agree in length. Nothing is inferred or reordered."""
    if stored.level_history is not None:
        raise _fail_order(
            "this sheet already records the order its levels were gained; a "
            "recorded order is kept as recorded"
        )
    if not order_ask(stored):
        raise _fail_order("this sheet is not asked for a level order")
    held = {c.class_record_key: c.level for c in stored.classes or ()}
    named: dict[str, int] = {}
    for key in order:
        named[key] = named.get(key, 0) + 1
    if not held or named != held:
        expected = ", ".join(f"{k} {n}" for k, n in held.items()) or "no class"
        raise _fail_order(
            f"the order must name each class this sheet holds once per level "
            f"of it ({expected}); it named "
            + (", ".join(f"{k} {n}" for k, n in named.items()) or "nothing")
        )
    gains = stored.hit_point_gains
    if gains is not None and len(gains) != len(order):
        raise _fail_order(
            f"{len(gains)} Hit Point gain(s) are recorded for {len(order)} level(s)"
        )
    return stored.model_copy(update={"level_history": order})


def _gm_awarded(session: Session, story_id: UUID, sheet_id: UUID) -> bool:
    """Whether a delivered Turn's GameMaster award of Heroic Inspiration is
    on this sheet's record (``rpg_roll_audit``: rolled back with any Turn
    that failed, so only a delivered award counts)."""
    from afterworlds.persistence.orm.rpg import RpgRollAuditORM
    from afterworlds.pipeline.rpg import inspiration

    # Keyed on the record's own provenance, whichever audit path wrote it
    # (a Turn with no roll, after a contest, or beside a roll).
    rows = session.scalars(
        sa.select(RpgRollAuditORM.modifiers_json).where(
            RpgRollAuditORM.story_id == str(story_id),
            RpgRollAuditORM.character_id == str(sheet_id),
            RpgRollAuditORM.modifiers_json.contains(inspiration.AWARD),
        )
    )
    for raw in rows:
        with contextlib.suppress(ValueError):
            found = json.loads(raw)
            if isinstance(found, dict) and found.get("operation") == inspiration.AWARD:
                return True
    return False


def heroic_preference_offered(
    session: Session, story_id: UUID, index: AuthorityIndex, stored: StoredCharacter
) -> bool:
    """Whether the sheet offers Heroic Inspiration's hidden-roll preference
    (#231; Owner guidance: set at acquisition): the character first got Heroic
    Inspiration from the GameMaster (an award on the record), the binding
    types the award and the reroll, and no gain source (Resourceful, Heroic
    Warrior) offers it at setup or advancement, whose choice stands."""
    return (
        not validation.heroic_inspiration_preference_offered(index, stored.state)
        and validation.heroic_inspiration_award_allows_preference(index)
        and _gm_awarded(session, story_id, stored.sheet_id)
    )


def _blocking(
    index: AuthorityIndex,
    state: Dnd5eCharacterState,
    problems: tuple[StateFailure, ...],
    held: bool,
) -> tuple[StateFailure, ...]:
    """Why *state* cannot gain a level now, before a class is chosen."""

    def fail(code: FailureCode, path: str, detail: str) -> tuple[StateFailure, ...]:
        return (StateFailure(code, path, detail),)

    table = advancement.thresholds(index)
    if table is None:
        return fail(
            FailureCode.MISSING_AUTHORITY,
            "experience_points",
            "A level is gained when Experience Points reach the Character "
            "Advancement table's total. This story's Rules Package does not "
            "state that table in full, so the game cannot check it.",
        )
    if order_ask(state):
        return fail(
            FailureCode.MISSING_STATE,
            "level_history",
            "Record the order this character's levels were gained on the sheet "
            "before a level is gained.",
        )
    if state.experience_points is None or not state.level_history:
        return fail(
            FailureCode.MISSING_STATE,
            "experience_points",
            "This sheet records no Experience Points or levels.",
        )
    level = len(state.level_history)
    if level >= len(table):
        return fail(
            FailureCode.BOUND_EXCEEDED,
            "level_history",
            f"Level {level} is the last level the Character Advancement table "
            "states.",
        )
    if state.experience_points < table[level]:
        return fail(
            FailureCode.BOUND_EXCEEDED,
            "experience_points",
            f"Level {level + 1} needs {table[level]} Experience Points; this "
            f"character has {state.experience_points}. Experience Points are "
            "awarded by the GameMaster in play.",
        )
    if held:
        return fail(
            FailureCode.INCONSISTENT,
            "hit_points.maximum",
            "A correction of this sheet is waiting for the GameMaster; a level "
            "can be gained once it is settled.",
        )
    if problems:
        return fail(
            FailureCode.INCONSISTENT,
            "hit_points.maximum",
            "The Hit Point maximum must match this build before a level is "
            "gained: repair it first.",
        )
    # A wrong or unmade increase or feat would change what the level is
    # judged on (a Constitution increase, the gain's maximum): put right or
    # chosen first, on the sheet.
    if wrong := feat_legality.blocking(index, state):
        return fail(
            FailureCode.INCONSISTENT,
            "ability_adjustments",
            "Repair this sheet's feats and ability scores before a level is "
            "gained: " + wrong[0].detail,
        )
    if unmade := feat_legality.choices(index, state):
        return fail(
            FailureCode.MISSING_STATE,
            "ability_adjustments",
            "Choose this sheet's open "
            + " and ".join(dict.fromkeys(f"{c.kind} ({c.source})" for c in unmade))
            + " before a level is gained.",
        )
    return ()


def advancement_blockers(
    index: AuthorityIndex,
    state: Dnd5eCharacterState,
    problems: tuple[StateFailure, ...] = (),
    held: bool = False,
) -> tuple[str, ...]:
    """Why *state* cannot gain a level under *index* now; empty when the
    Experience Point total reaches the next level of the bound Character
    Advancement table (``character-creation.md`` "Level Advancement") and
    the sheet is in order. Which class may take it is :func:`_offers`'."""
    return tuple(f.detail for f in _blocking(index, state, problems, held))


def _offers(
    index: AuthorityIndex, state: Dnd5eCharacterState, dice: DiceHandling
) -> tuple[LevelOffer, ...]:
    rules = sheet_legality.hit_point_rules(index)
    assert rules is not None  # noqa: S101 -- no Hit Point problems implies rules
    held = {c.class_record_key: c.level for c in state.classes or ()}
    # Each class held, then a first level in each other class of the binding.
    new = sorted(
        k for k in index.records if index.kind(k) is RecordKind.CLASS and k not in held
    )
    offers = []
    for key, level in (*held.items(), *((k, 0) for k in new)):
        die = rules.dice.get(key)
        mastery = advancement.mastery_choice(index, state, key)
        picks = advancement.level_choices(index, state, key) or (
            advancement.LevelChoices()
        )
        offers.append(
            LevelOffer(
                class_record_key=key,
                class_level=level + 1,
                die=die.value if die is not None else None,
                fixed_allowed=key in rules.fixed,
                rolled_by="server" if dice is DiceHandling.AI_ROLLS else "player",
                refusal=advancement.gain_refusal(index, state, key)
                or (None if die is not None else "This class states no Hit Point Die."),
                weapon_mastery_count=mastery.count if mastery else None,
                weapon_mastery_options=mastery.kinds if mastery else (),
                subclass_options=picks.subclasses,
                primal_knowledge_options=picks.primal_options,
                primal_knowledge_exchanges=picks.exchanges,
                primal_knowledge_fallback=picks.fallback,
                primal_knowledge_specialize=picks.specialize,
                primal_strength_options=picks.strength_options,
                heroic_inspiration_preference_offered=picks.heroic_preference,
                heroic_warrior_preference_offered=picks.warrior_preference,
                uncanny_metabolism_preference_offered=picks.metabolism_preference,
                tactical_mind_preference_offered=picks.tactical_preference,
                fighting_style_options=picks.fighting_style,
                fighting_style_replacing=picks.fighting_style_replacing,
                gain_choices=(
                    _gain_choices(index, state, key)
                    if level and advancement.gain_refusal(index, state, key) is None
                    else ()
                ),
            )
        )
    return tuple(offers)


def _gain_choices(
    index: AuthorityIndex, state: Dnd5eCharacterState, class_key: str
) -> tuple[mastery_legality.Choice, ...]:
    """The choices the next level in held *class_key* newly opens that
    :func:`_judge_revision` counts as missing, so they are made with the
    gain: a Weapon Mastery count that grows, a proficiency or Expertise
    choice (Deft Explorer). A choice already open on *state* is the sheet
    repair's, as before; a feat or Ability Score Improvement is not judged
    missing and is chosen on the sheet afterwards (``_blocking``). Primal
    Knowledge is the level's own pick (``LevelPicks``), never asked here."""
    raised = advancement._raised(state, class_key)
    mastered = {c.source for c in mastery_legality.choices(index, state)}
    proficient = {c.source for c in proficiency_legality.open_choices(index, state)}
    proficient.add(proficiency_legality.PRIMAL_KNOWLEDGE)
    return tuple(
        c for c in mastery_legality.choices(index, raised) if c.source not in mastered
    ) + tuple(
        mastery_legality.Choice(
            source=proficiency_legality.where(c.source),
            kind=c.kind,
            remaining=c.remaining,
            options=tuple(
                mastery_legality.Option(
                    proficiency_legality.grant_key(o.grant),
                    proficiency_legality.describe(o.grant),
                )
                for o in c.options
            ),
        )
        for c in proficiency_legality.open_choices(index, raised)
        if c.source not in proficient
    )


#: The key vocabularies :func:`_gain_choices` offers in (the hero's *choose*).
_GAIN_KEYS = (
    mastery_legality.PREFIX,
    *(f"{field}:" for field in proficiency_legality.GRANT_FIELDS),
)


def _gain_picked(
    index: AuthorityIndex, state: Dnd5eCharacterState, choose: tuple[str, ...]
) -> tuple[Dnd5eCharacterState, tuple[str, ...]]:
    """*state*, one level gained, with the hero's *choose* (keys of the
    offer's ``gain_choices``) made by the sheet repair's own modules, each
    refusing a key not offered on *state*; and what they record."""
    masteries = tuple(k for k in choose if k.startswith(mastery_legality.PREFIX))
    state, told = mastery_legality.edited(index, state, masteries, ())
    rest = tuple(k for k in choose if k not in masteries)
    if rest:
        state, more, _ = proficiency_legality.edited(index, state, rest, ())
        told += more
    return state, told


def _request_picks(request: DieRequest) -> advancement.LevelPicks:
    return advancement.LevelPicks(**{k: getattr(request, k) for k in _PICKS})


def _open_die_request(
    session: Session, story_id: UUID, stored: StoredCharacter
) -> DieRequest | None:
    """The sheet's open :class:`DieRequest`: its last ``pending`` or
    ``advanced`` event is a ``pending`` one, for this sheet's next level.
    Read by sheet (#231 M2, A-43): a companion's ``advanced`` after it does
    not hide the hero's request."""
    last = session.execute(
        sa.select(RpgSheetAdvancementORM)
        .where(
            RpgSheetAdvancementORM.story_id == str(story_id),
            RpgSheetAdvancementORM.sheet_id == str(stored.sheet_id),
            RpgSheetAdvancementORM.kind.in_(("pending", "advanced")),
        )
        .order_by(RpgSheetAdvancementORM.sequence.desc())
        .limit(1)
    ).scalar_one_or_none()
    if last is None or last.kind != "pending" or last.sheet_id != str(stored.sheet_id):
        return None
    payload = dict(last.payload)
    payload["weapon_mastery"] = tuple(payload.get("weapon_mastery", ()))
    payload["grants"] = tuple(payload.get("grants", ()))
    payload["chain"] = tuple(payload.get("chain", ()))
    payload["primal_strength"] = tuple(payload.get("primal_strength", ()))
    payload["choose"] = tuple(payload.get("choose", ()))
    request = DieRequest(**payload, event_id=last.event_id)
    if request.level != len(stored.state.level_history or ()) + 1:
        return None
    return request


def _load(
    session: Session, story_id: UUID, *, now: str
) -> tuple[StoredCharacter, AuthorityIndex]:
    rpg = get_rpg_session_state_by_story(session, story_id)
    if rpg is None:
        raise SubjectNotFoundError(f"no RPG session state for story {story_id}")
    stored = character_service.read_character(session, rpg.character_sheet_id)
    require_current(session, stored.binding, now=now)
    return stored, authority_index(session, stored.binding, now=now)


def _asks(index: AuthorityIndex, state: Dnd5eCharacterState) -> tuple[EvidenceAsk, ...]:
    rules = sheet_legality.hit_point_rules(index)
    if rules is None or state.hit_point_gains is not None:
        return ()
    return tuple(
        EvidenceAsk(
            level=number,
            class_record_key=key,
            die=(
                None
                if number == rules.level_1_at_character_level or key not in rules.dice
                else rules.dice[key].value
            ),
            fixed_allowed=key in rules.fixed,
        )
        for number, key in enumerate(state.level_history or (), start=1)
    )


def _corrected(
    index: AuthorityIndex,
    stored: Dnd5eCharacterState,
    evidence: tuple[HitPointGain, ...] | None,
) -> tuple[Dnd5eCharacterState, int]:
    """*stored* with its missing evidence recorded, and the maximum that
    build states. Refused when evidence is offered for levels that record it
    or the maximum cannot be established."""
    state = stored
    if evidence is not None:
        if stored.hit_point_gains is not None:
            raise InvalidStateError(
                (
                    StateFailure(
                        FailureCode.INCONSISTENT,
                        "hit_point_gains",
                        "this sheet already records how its Hit Points were "
                        "gained; recorded evidence is kept as recorded",
                    ),
                )
            )
        state = stored.model_copy(update={"hit_point_gains": evidence})
    maximum, failures = sheet_legality.stated_maximum(index, state)
    if maximum is None:
        raise InvalidStateError(failures)
    return state, maximum


def _repaired(
    index: AuthorityIndex,
    stored: Dnd5eCharacterState,
    evidence: tuple[HitPointGain, ...] | None,
) -> tuple[Dnd5eCharacterState, bool]:
    """*stored* with its missing evidence recorded and its maximum set to
    the one its build states, and whether that is the GameMaster's to finish.
    Only ``hit_point_gains`` and ``hit_points`` differ from *stored*; current
    Hit Points move only when they exceed the corrected maximum less any
    recorded ``maximum_reduction`` (``rules-glossary.md`` "Hit Points"; the
    same effective maximum ``pipeline/rpg/damage.py`` reads).

    When that effective maximum would be 0 or less the source's rule is
    death (``playing-the-game.md`` "Instant Death"), which a player's
    correction never decides: the state is returned with current Hit Points
    unmoved and ``True``, and the caller holds it for the GameMaster
    (:func:`settled_state`)."""
    state, maximum = _corrected(index, stored, evidence)
    assert state.hit_points is not None
    effective = maximum - (state.hit_points.maximum_reduction or 0)
    held = effective <= 0
    current = state.hit_points.current
    hit_points = state.hit_points.model_copy(
        update={
            "maximum": maximum,
            "current": current if held else min(current, effective),
        }
    )
    return state.model_copy(update={"hit_points": hit_points}), held


def _open_maximum_hold(
    index: AuthorityIndex,
    stored: Dnd5eCharacterState,
    before: Dnd5eCharacterState,
    after: Dnd5eCharacterState,
    held: bool,
) -> None:
    """#231 M1 AC2: a repair that would lower the stored maximum, or hold
    for the GameMaster a reduction that may leave none, while an increase
    the sheet does not record may raise Constitution, asks for that choice
    first (:mod:`.open_maximum`). Nothing is guessed, and no death is
    decided on a maximum the choice may raise. A lowering asks only when the
    *stored* sheet can take the choice: one whose Constitution it cannot
    read (an over-taken feat) cannot, and its repair goes first as before."""
    raised = open_maximum.rise(index, after)
    if raised == 0:
        return
    assert before.hit_points is not None and after.hit_points is not None
    maximum = after.hit_points.maximum
    reduction = after.hit_points.maximum_reduction or 0
    if held and (raised is None or maximum + raised - reduction > 0):
        what = "the reduction may leave no Hit Point maximum"
    elif (
        maximum < before.hit_points.maximum
        and open_maximum.rise(index, stored) is not None
    ):
        what = "this repair would lower the Hit Point maximum"
    else:
        return
    try:
        open_maximum.refuse(index, after, what)
    except AdjudicationRefusal as exc:
        raise InvalidStateError(
            (
                StateFailure(
                    FailureCode.MISSING_STATE, "ability_adjustments", exc.detail
                ),
            )
        ) from None


def _full_repair(
    index: AuthorityIndex,
    stored: Dnd5eCharacterState,
    evidence: tuple[HitPointGain, ...] | None,
    choose: tuple[str, ...] = (),
    remove: tuple[str, ...] = (),
    exchange: tuple[str, ...] | None = None,
    specialization: SkillSpecialization | None = None,
    level_order: tuple[str, ...] | None = None,
) -> tuple[Dnd5eCharacterState, bool, tuple[str, ...], tuple[str, ...]]:
    """The player's recorded *level_order*, first, for a sheet recording
    none (everything after is judged by it); a missing subclass the player
    picks, with the preferences it brings (first: what it gives, a Hit Point
    increase or a Speed, is then put right with the rest), :func:`_repaired`,
    then the proficiencies and
    training the sheet's sources determine, then the player's named picks,
    removals and Primal Knowledge exchange (:func:`proficiency_legality.edited`):
    the state, whether it is held, what changed, and the overlap warnings of
    the picks.

    With no evidence offered and a maximum the sheet cannot establish yet
    (no Hit Point evidence recorded), the Hit Points are left as stored and
    only the grants are repaired; with no grant to repair either, the Hit
    Point refusal stands. A held correction writes no field, so it takes no
    grant change either; picks or removals sent with one are refused."""
    unestablished: InvalidStateError | None = None
    ordered: tuple[str, ...] = ()
    if level_order is not None:
        if choose or remove or exchange or specialization:
            # The picks a view offered were judged without the order: an
            # order is recorded on its own (Hit Point evidence aside), and the
            # next review offers what it decides.
            raise _fail_order(
                "a level order is recorded on its own; make picks and removals "
                "once it is saved"
            )
        stored = _ordered(stored, level_order)
        if stored.hit_point_gains is not None:
            # Recorded evidence the order contradicts (a roll its class's die
            # cannot show, the level 1 amount elsewhere): both are kept as
            # recorded once saved, so such an order is never recorded.
            _, failures = sheet_legality.stated_maximum(index, stored)
            contradicted = tuple(
                f
                for f in failures
                if f.path.startswith("hit_point_gains")
                and f.code is not FailureCode.MISSING_STATE
            )
            if contradicted:
                raise InvalidStateError(contradicted)
        ordered = (
            "Level order recorded: "
            + ", ".join(f"level {n} {k}" for n, k in enumerate(level_order, start=1)),
        )
    else:
        _require_order(stored)
    picks = tuple(k for k in choose if k.startswith(advancement.SUBCLASS_PREFIXES))
    choose = tuple(k for k in choose if k not in picks)
    subclassed, chose, _ = advancement.subclass_chosen(index, stored, picks)
    # A gained feature's standing option, after the subclass that may bring it.
    options = tuple(k for k in choose if k.startswith(feature_options.PREFIX))
    choose = tuple(k for k in choose if k not in options)
    subclassed, opted = feature_options.chosen(index, subclassed, options)
    chose += opted
    picks += options
    # Feats and ability score increases, before the maximum is put right: a
    # Constitution increase changes it (``feat_legality``).
    built_picks = tuple(k for k in choose if k.startswith(feat_legality.PREFIX))
    built_drops = tuple(k for k in remove if k.startswith(feat_legality.PREFIX))
    choose = tuple(k for k in choose if k not in built_picks)
    remove = tuple(k for k in remove if k not in built_drops)
    subclassed, built = feat_legality.edited(
        index, subclassed, built_picks, built_drops
    )
    subclassed, built_added = feat_legality.repaired(index, subclassed)
    chose += built + built_added
    picks += built_picks + built_drops
    try:
        state, held = _repaired(index, subclassed, evidence)
    except InvalidStateError as exc:
        if evidence is not None:
            raise
        state, held, unestablished = subclassed, False, exc
    _open_maximum_hold(index, stored, subclassed, state, held)
    if held:
        # The held event records the evidence alone, so an order sent with it
        # would be lost: it is recorded first, on its own.
        if picks or choose or remove or exchange or specialization or ordered:
            raise InvalidStateError(
                (
                    StateFailure(
                        FailureCode.INCONSISTENT,
                        "hit_points.maximum_reduction",
                        "this correction goes to the GameMaster and changes no "
                        "field; send proficiency changes once it is settled",
                    ),
                )
            )
        return state, held, ordered, ()
    # Subclass, Speed and damage-response removals are judged on the sheet as
    # stored.
    subclasses = tuple(k for k in remove if k.startswith(advancement.SUBCLASS_KEY))
    state, dropped = advancement.subclass_removed(index, state, subclasses)
    remove = tuple(k for k in remove if k not in subclasses)
    traits = tuple(k for k in remove if k.startswith(_TRAIT_KEYS))
    state, removed = trait_legality.edited(index, state, traits)
    removed = ordered + chose + dropped + removed
    # An origin pick first, so the grants it determines are added with it.
    origins = tuple(k for k in choose if k.startswith(trait_legality.CHOICE_PREFIX))
    choose = tuple(k for k in choose if k not in origins)
    state, picked = trait_legality.chosen(index, state, origins)
    removed += picked
    # An Order role or a class cantrip in place of an off-list one.
    orders = tuple(k for k in choose if k.startswith(order_roles.PREFIXES))
    choose = tuple(k for k in choose if k not in orders)
    state, roles = order_roles.chosen(index, state, orders)
    removed += roles
    # Weapon Mastery kinds removed, then chosen.
    masteries = tuple(k for k in choose if k.startswith(mastery_legality.PREFIX))
    unmastered = tuple(k for k in remove if k.startswith(mastery_legality.PREFIXES))
    choose = tuple(k for k in choose if k not in masteries)
    remove = tuple(k for k in remove if k not in unmastered)
    state, kinds = mastery_legality.edited(index, state, masteries, unmastered)
    removed += kinds
    # Fighting Style entries removed, then the feat or option chosen.
    styles = tuple(k for k in choose if k.startswith(fighting_style.PREFIX))
    unstyled = tuple(k for k in remove if k.startswith(fighting_style.PREFIX))
    choose = tuple(k for k in choose if k not in styles)
    remove = tuple(k for k in remove if k not in unstyled)
    state, picked_styles = fighting_style.edited(index, state, styles, unstyled)
    removed += picked_styles
    state, added = trait_legality.repaired(index, state)
    removed += added
    state, derived = sheet_legality.derived_repaired(index, state)
    removed += derived
    remove = tuple(k for k in remove if k not in traits)
    state, changes = proficiency_legality.repaired(index, state)
    state, edits, warnings = proficiency_legality.edited(
        index, state, choose, remove, exchange, specialization
    )
    if unestablished is not None and not removed + changes + edits:
        raise unestablished
    return state, held, removed + changes + edits, warnings


#: A feat's hidden-roll preference set by the pick that gains it (#231 M2):
#: the field, the feat's name and what the set value means.
_FEAT_PREFERENCES = {
    "savage_attacker_hidden_hit": (
        "Savage Attacker",
        "on a hidden weapon hit, roll the damage dice twice and use the higher roll",
    ),
    "alert_hidden_initiative": (
        "Alert",
        "on a hidden Initiative, swap to the highest willing ally's Initiative, "
        "and agree to any swap that raises yours",
    ),
}


def _proposal(
    before: Dnd5eCharacterState,
    after: Dnd5eCharacterState,
    held: bool,
    grants: tuple[str, ...] = (),
    warnings: tuple[str, ...] = (),
    unrecorded: tuple[str, ...] = (),
) -> RepairProposal:
    assert before.hit_points is not None and after.hit_points is not None
    return RepairProposal(
        maximum_from=before.hit_points.maximum,
        maximum_to=after.hit_points.maximum,
        current_from=before.hit_points.current,
        current_to=after.hit_points.current,
        maximum_reduction=after.hit_points.maximum_reduction or 0,
        held=held,
        grants=grants,
        warnings=warnings,
        unrecorded=unrecorded,
    )


# ---------------------------------------------------------------------------
# A correction held for the GameMaster (Owner ruling of 2026-12-07)
# ---------------------------------------------------------------------------


def _held_event(
    session: Session, story_id: UUID, stored: StoredCharacter
) -> RpgSheetCorrectionORM | None:
    """The story's waiting correction: its latest event, when that is a
    ``held`` made against the sheet's current revision. One the sheet has
    since moved past (an adoption, say) has lapsed."""
    last = session.execute(
        sa.select(RpgSheetCorrectionORM)
        .where(RpgSheetCorrectionORM.story_id == str(story_id))
        .order_by(RpgSheetCorrectionORM.sequence.desc())
        .limit(1)
    ).scalar_one_or_none()
    if (
        last is None
        or last.kind != "held"
        or last.sheet_id != str(stored.sheet_id)
        or last.sheet_revision != stored.revision
    ):
        return None
    return last


def _refuse_while_held(
    session: Session, story_id: UUID, stored: StoredCharacter
) -> None:
    # A revision lapses the hold (:func:`_held_event`): no write may cancel it.
    if _held_event(session, story_id, stored) is not None:
        raise InvalidStateError(
            (
                StateFailure(
                    FailureCode.INCONSISTENT,
                    "hit_points.maximum_reduction",
                    "a correction of this sheet is already waiting for the "
                    "GameMaster, who settles it in the story's next turn",
                ),
            )
        )


def _append(
    session: Session,
    story_id: UUID,
    stored: StoredCharacter,
    kind: str,
    payload: dict[str, Any],
    *,
    turn_id: UUID | None = None,
    now: str,
    log: type[RpgSheetCorrectionORM | RpgSheetAdvancementORM] = RpgSheetCorrectionORM,
) -> str:
    last = session.execute(
        sa.select(sa.func.max(log.sequence)).where(log.story_id == str(story_id))
    ).scalar()
    event_id = str(uuid4())
    session.add(
        log(
            event_id=event_id,
            story_id=str(story_id),
            sheet_id=str(stored.sheet_id),
            sequence=(last or 0) + 1,
            kind=kind,
            sheet_revision=stored.revision,
            turn_id=None if turn_id is None else str(turn_id),
            payload=payload,
            recorded_at=now,
        )
    )
    try:
        session.flush()
    except sa.exc.IntegrityError as exc:
        # Another request appended first (or this Turn already awarded):
        # this one read a stale log.
        raise StaleRevisionError(
            f"story {story_id}'s {log.__tablename__} changed"
        ) from exc
    return event_id


def _evidence_json(
    evidence: tuple[HitPointGain, ...] | None,
) -> list[dict[str, Any]] | None:
    return None if evidence is None else [g.model_dump(mode="json") for g in evidence]


def _hit_points_json(state: Dnd5eCharacterState) -> dict[str, Any]:
    assert state.hit_points is not None
    return {
        "maximum": state.hit_points.maximum,
        "current": state.hit_points.current,
        "maximum_reduction": state.hit_points.maximum_reduction,
        "dead": state.death_state is not None and state.death_state.dead,
    }


def held_correction(
    session: Session, story_id: UUID, *, now: str
) -> HeldCorrection | None:
    """The story's waiting correction, rebuilt from the stored sheet and the
    evidence its ``held`` event records; ``None`` when none waits."""
    # Every RPG Turn asks this: a story with no hold must not need a
    # readable sheet (no 2b character, a superseded binding) to be played.
    latest = session.execute(
        sa.select(RpgSheetCorrectionORM.kind)
        .where(RpgSheetCorrectionORM.story_id == str(story_id))
        .order_by(RpgSheetCorrectionORM.sequence.desc())
        .limit(1)
    ).scalar_one_or_none()
    if latest != "held":
        return None
    stored, index = _load(session, story_id, now=now)
    event = _held_event(session, story_id, stored)
    if event is None:
        return None
    recorded = event.payload.get("hit_point_evidence")
    evidence = (
        None
        if recorded is None
        else tuple(HitPointGain.model_validate(g) for g in recorded)
    )
    state, maximum = _corrected(index, stored.state, evidence)
    assert state.hit_points is not None
    return HeldCorrection(
        story_id=story_id,
        sheet_id=stored.sheet_id,
        revision=stored.revision,
        state=state,
        maximum=maximum,
        reduction=state.hit_points.maximum_reduction or 0,
    )


def turn_ruling(
    session: Session, story_id: UUID, turn_id: UUID
) -> Literal["settled", "deferred"] | None:
    """The correction event *turn_id* wrote for the story, if that Turn
    settled or deferred a held correction (read for the Owner decision of
    2026-12-08: Afterworlds covers such a Turn's provider cost)."""
    kind = session.execute(
        sa.select(RpgSheetCorrectionORM.kind).where(
            RpgSheetCorrectionORM.story_id == str(story_id),
            RpgSheetCorrectionORM.turn_id == str(turn_id),
        )
    ).scalar_one_or_none()
    if kind == "settled":
        return "settled"
    return "deferred" if kind == "deferred" else None


def settled_state(held: HeldCorrection, timing: ReductionTiming) -> Dnd5eCharacterState:
    """The sheet a held correction leaves once the GameMaster has verified
    the reduction (Owner ruling of 2026-12-07). Pure. The maximum becomes the
    one the build states, and:

    * ``expired``: the reduction has ended, so it is cleared and the repair
      finishes as any other (current Hit Points capped at the maximum);
    * ``active_same_round``: the reduction took effect in the round still
      under way, so the corrected maximum is what it reduced: a Hit Point
      maximum of 0 is death (``playing-the-game.md`` "Instant Death");
    * ``active_later_round``: the reduction still applies but its round has
      passed. The character lived through it on a maximum the game stored
      wrongly, and is not killed in retrospect: the reduction is lowered so
      that 1 Hit Point of maximum is left, and current Hit Points are capped
      there.

    A dead character stays dead and one at 0 Hit Points stays there: nothing
    here raises current Hit Points or clears a death state."""
    state = held.state
    assert state.hit_points is not None
    reduction: int | None = held.reduction
    death = state.death_state
    if timing == "expired":
        reduction = None
    elif timing == "active_later_round":
        reduction = held.maximum - 1
    elif death is None or not death.dead:
        death = DeathState(successes=0, failures=0, stable=False, dead=True)
    effective = max(held.maximum - (reduction or 0), 0)
    hit_points = state.hit_points.model_copy(
        update={
            "maximum": held.maximum,
            "maximum_reduction": reduction,
            "current": min(state.hit_points.current, effective),
        }
    )
    return state.model_copy(update={"hit_points": hit_points, "death_state": death})


def settle(
    session: Session, ruling: CorrectionRuling, *, turn_id: UUID, now: str
) -> StoredCharacter:
    """Write a held correction as the GameMaster's determination settles it,
    with its ``settled`` event, in the caller's (the delivered Turn's)
    transaction. Refused, unwritten, when the correction no longer waits at
    the revision the Turn read, or when death is asked for outside a tracked
    encounter (there is no round for the reduction to share).

    A deferral (:data:`UNRESOLVED`) writes no field of the sheet: its
    ``deferred`` event releases the hold, so ordinary Turns go on, and the
    player may ask for the repair again (:func:`repair`) once the story
    supports a determination."""
    held, timing, basis = ruling.held, ruling.timing, ruling.basis
    encounter_round = ruling.encounter_round
    waiting = held_correction(session, held.story_id, now=now)
    if waiting is None or waiting.revision != held.revision:
        raise StaleRevisionError(
            f"the sheet correction held at revision {held.revision} no longer waits"
        )
    if timing == UNRESOLVED:
        unchanged = character_service.read_character(session, held.sheet_id)
        _append(
            session,
            held.story_id,
            unchanged,
            "deferred",
            {
                "timing": timing,
                "basis": basis,
                "decided": "gamemaster",
                "encounter_round": encounter_round,
                "hit_points": _hit_points_json(unchanged.state),
            },
            turn_id=turn_id,
            now=now,
        )
        return unchanged
    if timing not in REDUCTION_TIMINGS or (
        timing == "active_same_round" and encounter_round is None
    ):
        raise InvalidStateError(
            (
                StateFailure(
                    FailureCode.INCONSISTENT,
                    "hit_points.maximum_reduction",
                    f"{timing!r} is not a determination this correction can take",
                ),
            )
        )
    before = character_service.read_character(session, held.sheet_id)
    after = settled_state(waiting, timing)
    stored = revise_character(
        session, held.sheet_id, after, expected_revision=held.revision, now=now
    )
    supplied = before.state.hit_point_gains is None
    _append(
        session,
        held.story_id,
        before,
        "settled",
        {
            "timing": timing,
            "basis": basis,
            "decided": "gamemaster",
            "encounter_round": encounter_round,
            "hit_point_evidence": _evidence_json(
                after.hit_point_gains if supplied else None
            ),
            "before": _hit_points_json(before.state),
            "after": _hit_points_json(after),
        },
        turn_id=turn_id,
        now=now,
    )
    return stored


def review(session: Session, story_id: UUID, *, now: str) -> SheetReview:
    """The story's character as its player may revise it: what is wrong with
    the Hit Point maximum, the evidence to supply, and the repair on offer."""
    stored, index = _load(session, story_id, now=now)
    state = stored.state
    problems = sheet_legality.hit_point_failures(index, state)
    asked = order_ask(state)
    if _order_unknown(state):
        # The initial class, level-1 grants, Hit Points and feature timing
        # all turn on the order: nothing judged by it is offered until the
        # player records it (#231 AC2). Recorded fields are shown as stored.
        waiting = _held_event(session, story_id, stored) is not None
        return SheetReview(
            stored=stored,
            problems=problems,
            asks=(),
            proposal=None,
            advancement_blockers=advancement_blockers(index, state, problems, waiting),
            correction_held=waiting,
            grant_problems=(
                StateFailure(
                    FailureCode.MISSING_STATE,
                    "level_history",
                    "This multiclass sheet does not record the order its levels "
                    "were gained, which decides its initial class, level 1 "
                    "proficiencies and Hit Points. Record it to have the sheet "
                    "checked.",
                ),
            ),
            order_ask=() if waiting else asked,
        )
    grant_problems = proficiency_legality.grant_failures(index, state)
    trait_problems = trait_legality.failures(index, state)
    trait_problems += sheet_legality.derived_failures(index, state)
    trait_problems += order_roles.failures(index, state)
    trait_problems += mastery_legality.failures(index, state)
    # An unchosen style is offered (``style_choices``), not a problem: it may
    # stay pending, and a sheet without one is otherwise whole.
    trait_problems += tuple(
        f
        for f in fighting_style.failures(index, state)
        if f.code is not FailureCode.MISSING_STATE
    )
    # Likewise an unchosen feat or increase (``build_choices``).
    trait_problems += tuple(
        f
        for f in feat_legality.failures(index, state)
        if f.code is not FailureCode.MISSING_STATE
    )
    # An established sheet's class entries are never judged again on today's
    # scores (``advancement.entry_failures`` is for setup and new entries).
    # A missing subclass is named: the review offers the pick.
    subclass_problems = advancement.subclass_failures(index, state, missing=True)
    waiting = _held_event(session, story_id, stored) is not None
    proposal = None
    if (
        (problems and state.hit_point_gains is not None)
        or grant_problems
        or trait_problems
    ) and not waiting:
        # Not established: ``problems`` says why already.
        with contextlib.suppress(InvalidStateError):
            after, held, changes, _ = _full_repair(index, state, None)
            assert after.hit_points is not None and state.hit_points is not None
            if changes or after.hit_points != state.hit_points:
                proposal = _proposal(state, after, held, changes)
    # What is left to the player once the sources' own repair is made.
    closed = waiting or (proposal is not None and proposal.held)
    base = state if closed else proficiency_legality.repaired(index, state)[0]
    blockers = advancement_blockers(index, state, problems, waiting)
    table = advancement.thresholds(index)
    level = len(state.level_history or ())
    reached = (
        None
        if table is None or state.experience_points is None
        else advancement.reached_level(table, state.experience_points)
    )
    exchanges = () if closed else proficiency_legality.primal_exchanges(index, base)
    specialize: tuple[SkillSpecialization, ...] | None = None
    fallback_blocked = None
    primal = next(
        (
            c
            for c in (() if closed else proficiency_legality.open_choices(index, base))
            if c.source == proficiency_legality.PRIMAL_KNOWLEDGE
        ),
        None,
    )
    if primal is not None and not primal.options and not exchanges:
        unplaced = proficiency_legality.primal_unplaced(index, base)
        if unplaced:
            fallback_blocked = proficiency_legality.unplaced_refusal(unplaced)
        else:
            specialize = proficiency_legality.primal_fallback(index, base)
    return SheetReview(
        stored=stored,
        problems=problems,
        # Nothing more is asked of the player while the GameMaster's ruling waits.
        asks=() if waiting else _asks(index, state),
        proposal=proposal,
        advancement_blockers=blockers,
        correction_held=waiting,
        next_level_at=(
            table[level] if table is not None and 0 < level < len(table) else None
        ),
        reached_level=reached,
        offers=(
            () if blockers else _offers(index, state, _dice_handling(session, story_id))
        ),
        die_request=_open_die_request(session, story_id, stored),
        grant_problems=grant_problems
        + armor_class_legality.failures(index, state)
        + trait_problems
        + subclass_problems,
        trait_findings=() if closed else trait_legality.findings(index, state),
        origin_choices=() if closed else trait_legality.origin_choices(index, state),
        order_choices=() if closed else order_roles.choices(index, state),
        mastery_choices=() if closed else mastery_legality.choices(index, state),
        mastery_findings=() if closed else mastery_legality.findings(index, state),
        style_choices=() if closed else fighting_style.choices(index, state),
        style_findings=() if closed else fighting_style.findings(index, state),
        build_choices=() if closed else feat_legality.choices(index, state),
        build_findings=() if closed else feat_legality.findings(index, state),
        option_choices=() if closed else feature_options.choices(index, state),
        subclass_findings=(
            () if closed else advancement.subclass_findings(index, state)
        ),
        subclass_choices=(() if closed else advancement.subclass_choices(index, state)),
        # Nothing is offered while the GameMaster's ruling waits, or when the
        # repair on offer is one (it writes no field, so takes no pick).
        choices=() if closed else proficiency_legality.open_choices(index, base),
        findings=() if closed else proficiency_legality.findings(index, base),
        exchanges=exchanges,
        specialize=specialize,
        fallback_blocked=fallback_blocked,
        primal_strength_options=validation.primal_strength_options(index, state),
        base_armor_class_options=armor_class_legality.choices(index, state),
        heroic_preference_offered=heroic_preference_offered(
            session, story_id, index, stored
        ),
        feat_preference_offers=validation.feat_preference_offers(index),
        # A single class's only order, for the player to confirm (#231 AC2).
        order_ask=() if waiting else asked,
        overlaps=(
            tuple(
                proficiency_legality.overlap(pick, other)
                for pick, other in proficiency_legality.report(index, state).overlaps
            )
            if proficiency_legality.stated(index, state)
            else ()
        ),
    )


def _dice_handling(session: Session, story_id: UUID) -> DiceHandling:
    rpg = get_rpg_session_state_by_story(session, story_id)
    assert rpg is not None  # noqa: S101 -- ``_load`` read it
    return rpg.dice_handling


def award_experience(
    session: Session,
    story_id: UUID,
    award: ExperienceAward,
    *,
    turn_id: UUID,
    expected_revision: int,
    now: str,
) -> StoredCharacter:
    """Add the GameMaster's award to the story's character, in the caller's
    (the delivered Turn's) transaction, with its ``awarded`` event.

    The award is the GameMaster's act (``rules-glossary.md`` "Experience
    Points"): it reaches here only from the adjudication pass's tool call,
    and no route takes one from the player. Refused, unwritten, when the
    sheet moved since the Turn read it, when the amount is not a positive
    whole number, when the sheet records no total, or when this Turn has
    already awarded (the event is unique per Turn). Nothing else changes: a
    level is gained only by the player's own confirmed :func:`advance`.

    An encounter settlement (CRD Issue 15d, #231 policy B) is proved again
    here, in this transaction, and must pay what the Turn was told. It is
    written whole or not at all: the settlement (one per encounter), each
    defeat paid for (keyed by the creature and its occurrence, so a defeat
    pays once whatever Turn claims it again) and every helper's share by identity, the
    character's with its ``awarded`` event. A character outside the helpers,
    or a share of 0, leaves the sheet as it is. The ``awarded`` event names
    only the character's own amount and the settlement's id; the encounter,
    its pool, helpers and rationale stay on the private settlement row."""
    from afterworlds.services import companions as companions_service

    companions = dict(award.companions)
    stored, _ = _load(session, story_id, now=now)
    if stored.revision != expected_revision:
        raise StaleRevisionError(
            f"the sheet is at revision {stored.revision}, not {expected_revision}"
        )
    settlement = award.settlement
    settlement_id = str(uuid4())
    events: dict[UUID, str] = {}
    if settlement is not None:
        proved = encounter_rewards.encounter_settlement(
            session, story_id, stored.sheet_id, settlement.claim, now=now
        )
        if proved != settlement or award.amount != character_share(
            proved, stored.sheet_id
        ):
            raise StaleRevisionError("the encounter settlement's evidence changed")
        # #231 M2 (A-24, A-25, A-28): every other character helper is an open
        # classed companion the Turn read; each is credited its share here,
        # by its own compare-and-swap, with its own ``awarded`` event.
        open_now = companions_service.open_companions(session, story_id)
        for kind, helper in proved.helpers:
            if kind != "character" or helper == stored.sheet_id:
                continue
            if helper not in open_now or helper not in companions:
                raise StaleRevisionError(
                    "a character helper is not an open companion this Turn read"
                )
            if proved.share:
                _, events[helper] = _credit(
                    session,
                    story_id,
                    character_service.read_character(session, helper),
                    proved.share,
                    award.reason,
                    settlement_id,
                    turn_id=turn_id,
                    expected_revision=companions[helper],
                    now=now,
                )
        if award.amount == 0:
            _settle(session, story_id, settlement, settlement_id, turn_id, events, now)
            return stored
    revised, events[stored.sheet_id] = _credit(
        session,
        story_id,
        stored,
        award.amount,
        award.reason,
        None if settlement is None else settlement_id,
        turn_id=turn_id,
        expected_revision=expected_revision,
        now=now,
    )
    if settlement is not None:
        _settle(session, story_id, settlement, settlement_id, turn_id, events, now)
    return revised


def _credit(
    session: Session,
    story_id: UUID,
    stored: StoredCharacter,
    amount: int,
    reason: str,
    settlement_id: str | None,
    *,
    turn_id: UUID,
    expected_revision: int,
    now: str,
) -> tuple[StoredCharacter, str]:
    """*amount* added to *stored*'s total by compare-and-swap, with its own
    ``awarded`` event naming the Turn; the revised sheet and the event id."""
    before = stored.state.experience_points
    if (
        isinstance(amount, bool)
        or not isinstance(amount, int)
        or amount < 1
        or before is None
    ):
        raise InvalidStateError(
            (
                StateFailure(
                    FailureCode.INCONSISTENT,
                    "experience_points",
                    "an award is a positive whole number of Experience Points "
                    "added to a sheet that records its total",
                ),
            )
        )
    if stored.revision != expected_revision:
        raise StaleRevisionError(
            f"the sheet is at revision {stored.revision}, not {expected_revision}"
        )
    after = stored.state.model_copy(update={"experience_points": before + amount})
    revised = revise_character(
        session, stored.sheet_id, after, expected_revision=expected_revision, now=now
    )
    event_id = _append(
        session,
        story_id,
        stored,
        "awarded",
        {
            "basis": "challenge" if settlement_id is None else "creatures",
            "amount": amount,
            "reason": reason,
            "decided": "gamemaster",
            "experience_points_before": before,
            "experience_points_after": before + amount,
            **(
                {}
                if settlement_id is None
                else {
                    "amount_from": "encounter_share",
                    "settlement_id": settlement_id,
                }
            ),
        },
        turn_id=turn_id,
        now=now,
        log=RpgSheetAdvancementORM,
    )
    return revised, event_id


def character_share(
    settlement: encounter_rewards.EncounterSettlement, sheet_id: UUID
) -> int:
    """The story's character's share: 0 when not among the helpers."""
    return settlement.share if ("character", sheet_id) in settlement.helpers else 0


def _settle(
    session: Session,
    story_id: UUID,
    settlement: encounter_rewards.EncounterSettlement,
    settlement_id: str,
    turn_id: UUID,
    events: Mapping[UUID, str],
    now: str,
) -> None:
    """Write *settlement*: its row with the private record as its payload,
    each creature paid for, and every helper's share by identity (each
    character's naming its own ``awarded`` event in *events*, if paid)."""
    session.add(
        RpgXpSettlementORM(
            settlement_id=settlement_id,
            story_id=str(story_id),
            encounter_id=str(settlement.encounter_id),
            turn_id=str(turn_id),
            pool=settlement.pool,
            helpers=len(settlement.helpers),
            share=settlement.share,
            payload=settlement.record,
            recorded_at=now,
        )
    )
    try:
        # The parent row first: SQLite checks each foreign key as it lands.
        session.flush()
    except sa.exc.IntegrityError as exc:
        raise StaleRevisionError("this encounter was already settled") from exc
    for reward in settlement.rewards:
        session.add(
            RpgXpSettlementCreatureORM(
                creature_id=str(reward.creature_id),
                occurrence=reward.occurrence,
                settlement_id=settlement_id,
                story_id=str(story_id),
                experience_points=reward.experience_points,
                evidence={
                    **reward.evidence,
                    "template": reward.template,
                    "outcome": reward.outcome,
                },
            )
        )
    for kind, subject in settlement.helpers:
        session.add(
            RpgXpShareORM(
                share_id=str(uuid4()),
                settlement_id=settlement_id,
                story_id=str(story_id),
                sheet_id=str(subject) if kind == "character" else None,
                creature_id=str(subject) if kind == "creature" else None,
                experience_points=settlement.share,
                event_id=events.get(subject) if kind == "character" else None,
            )
        )
    try:
        session.flush()
    except sa.exc.IntegrityError as exc:
        raise StaleRevisionError(
            "this encounter or a creature in it was already paid"
        ) from exc


def _unresolved_sequences(session: Session, story_id: UUID) -> int:
    """The story's action-resolution sequences still open (a pending roll
    always belongs to one): :func:`blocking_events` without the turn lease."""
    from afterworlds.persistence.orm.rpg import ActionResolutionSequenceORM

    return int(
        session.execute(
            sa.select(sa.func.count())
            .select_from(ActionResolutionSequenceORM)
            .where(
                ActionResolutionSequenceORM.story_id == str(story_id),
                ActionResolutionSequenceORM.status.in_(
                    ("active", "ready_for_narration")
                ),
            )
        ).scalar_one()
    )


def advance(
    session: Session,
    story_id: UUID,
    class_record_key: str,
    method: Literal["fixed", "rolled"],
    *,
    expected_revision: int,
    confirm: bool,
    dice: DiceService,
    now: str,
    roll: int | None = None,
    weapon_mastery: tuple[str, ...] = (),
    picks: advancement.LevelPicks = advancement.LevelPicks(),  # noqa: B008
    companion: UUID | None = None,
    choose: tuple[str, ...] = (),
    turn_id: UUID | None = None,
) -> LevelGain:
    """Gain the next level in *class_record_key* (``character-creation.md``
    "Gaining a Level"), one level per confirmed request. With *confirm*
    false nothing is written and nothing is rolled. A level whose offer has
    a Weapon Mastery choice takes *weapon_mastery*, that many distinct kinds
    it admits (:func:`advancement.mastery_refusal`), and one whose offer has
    a subclass or Primal Knowledge choice takes *picks*, by the keys offered
    (:func:`advancement.picks_refusal`; with every Barbarian skill held, the
    Owner's exchange of an earlier choice's pick); both are recorded with the
    level, and under ``player_rolls`` they are stored with the request and
    its result gains the level with them. Nothing is chosen for the player.

    The Hit Points are the class's fixed value or its Hit Point Die, and
    no die result is ever replaced:

    * ``ai_rolls``: the server rolls, in this transaction, only on
      confirmation. Its raw result is stored as the level's evidence and in
      the ``advanced`` event; the result is returned only with the commit,
      and the same request repeated is stale.
    * ``player_rolls``: confirming ``rolled`` without *roll* stores the
      player's :class:`DieRequest` (a ``pending`` event; the sheet does not
      change) before any result exists; repeating it returns the same
      request. Confirming with *roll* (the face the player rolled, 1 to the
      die's size) gains the level against that request. While it is open,
      the fixed value, another class and a new request are refused, so the
      method cannot change after the die is cast; once used, the request is
      closed and the same result submitted again is stale.

    The maximum is :func:`sheet_legality.stated_maximum`'s (the gain's
    minimum and the Constitution modifier); current Hit Points do not move.

    Refused, with nothing written or rolled: a revision other than the one
    reviewed; a roll or turn still in progress; anything
    :func:`advancement_blockers` names; a key that is not a class, a new
    class whose prerequisite or entry grants are not met or recordable, or a
    class level not admitted (:func:`advancement.gain_refusal`); the fixed
    value where the rules state none; a Weapon Mastery selection the level
    does not take, or one other than the open request's; anything the open
    request excludes; a *roll* with no open request, in a preview, or
    outside the die; or a level the 2b validator would refuse.

    #231 M2 (K-10, A-26, A-27): with *companion*, the GameMaster's level for
    that open classed companion of the story, on its own sheet, by the same
    validation. Its die is the server's whatever the story's dice (never the
    Sojourner's, so no request is stored), and its ``advanced`` event names
    the delivered Turn (*turn_id*). A hidden-roll preference is never
    recorded on it. The GameMaster's *choose* keys make, with the level,
    what the hero's sheet would ask afterwards
    (:func:`companions.level_picked`), before validation and any die; a
    choice left open refuses the level.

    #231 M2: the hero's *choose* keys are only those of the offer's
    ``gain_choices`` (what the level newly opens and the revision gate
    requires made with it, :func:`_gain_choices`), made before validation
    and any die and stored with a player's die request like every other
    pick. One left unmade refuses the level by the unchanged gate; a feat
    or other sheet choice is made on the sheet.
    """
    if companion is None:
        if any(not k.startswith(_GAIN_KEYS) for k in choose):
            raise InvalidStateError(
                (
                    StateFailure(
                        FailureCode.INCONSISTENT,
                        "level_history",
                        "the hero's feats and other sheet choices are made on "
                        "the sheet",
                    ),
                )
            )
        stored, index = _load(session, story_id, now=now)
        handling = _dice_handling(session, story_id)
    else:
        from afterworlds.services import companions as companions_service

        companions_service.require_companion(session, story_id, companion)
        if (
            picks.primal_strength
            or picks.heroic_inspiration_hidden_reroll is not None
            or picks.heroic_warrior_hidden_turn is not None
            or picks.uncanny_metabolism_hidden_initiative is not None
            or picks.tactical_mind_hidden_fail is not None
        ):
            raise InvalidStateError(
                (
                    StateFailure(
                        FailureCode.INCONSISTENT,
                        "level_history",
                        "a hidden-roll preference is the Sojourner's alone and "
                        "is never set on a companion's sheet",
                    ),
                )
            )
        stored = character_service.read_character(session, companion)
        require_current(session, stored.binding, now=now)
        index = authority_index(session, stored.binding, now=now)
        handling = DiceHandling.AI_ROLLS
    if stored.revision != expected_revision:
        raise StaleRevisionError(
            f"the sheet is at revision {stored.revision}, not {expected_revision}"
        )
    if (
        blocking_events(session, {str(story_id)})
        if companion is None
        # A companion's level is the GameMaster's Turn's own operation, made
        # under that Turn's lease; an unresolved roll of the story still waits.
        else _unresolved_sequences(session, story_id)
    ):
        raise AffectedEventsPendingError(
            "finish the roll or turn in progress before changing the sheet"
        )
    state = stored.state
    problems = sheet_legality.hit_point_failures(index, state)
    held = _held_event(session, story_id, stored) is not None
    blocking = _blocking(index, state, problems, held)
    if blocking:
        raise InvalidStateError(blocking)
    offer = next(
        (
            o
            for o in _offers(index, state, handling)
            if o.class_record_key == class_record_key
        ),
        None,
    )
    refusal = (
        advancement.gain_refusal(index, state, class_record_key)
        if offer is None
        else offer.refusal
    )
    request = _open_die_request(session, story_id, stored)
    if refusal is None and offer is not None:
        if request is not None and (class_record_key, method) != (
            request.class_record_key,
            "rolled",
        ):
            refusal = (
                f"A {request.die} roll is requested for level {request.level} in "
                f"{request.class_record_key.rsplit('.', 1)[-1].title()}: enter "
                "the result you rolled."
            )
        elif method == "fixed" and not offer.fixed_allowed:
            refusal = "The bound rules state no fixed value for this class."
        elif roll is not None and (request is None or not confirm):
            refusal = (
                "A die result is accepted only on confirmation, for a roll "
                "requested first."
            )
        elif request is not None and weapon_mastery not in ((), request.weapon_mastery):
            refusal = (
                "The Weapon Mastery choice was made with the roll request and "
                "cannot be changed now."
            )
        elif request is not None and picks not in (
            advancement.LevelPicks(),
            _request_picks(request),
        ):
            refusal = (
                "The subclass and Primal Knowledge choices were made with the "
                "roll request and cannot be changed now."
            )
        elif request is not None and choose not in ((), request.choose):
            refusal = (
                "This level's choices were made with the roll request and "
                "cannot be changed now."
            )
        elif companion is None and (
            len(set(choose)) != len(choose)
            or not set(choose) <= {o.key for c in offer.gain_choices for o in c.options}
        ):
            refusal = (
                "Choose only what this level offers, each once; make the "
                "sheet's other choices on the sheet."
            )
        else:
            if request is not None:
                weapon_mastery = request.weapon_mastery
                picks = _request_picks(request)
                choose = request.choose
            # Judged before any die and before a request is stored, and again
            # at the result: a stored pick the sheet no longer offers refuses.
            refusal = advancement.mastery_refusal(
                advancement.mastery_choice(index, state, class_record_key),
                weapon_mastery,
            ) or advancement.picks_refusal(
                advancement.level_choices(index, state, class_record_key), picks
            )
    if refusal is not None or offer is None:
        raise InvalidStateError(
            (StateFailure(FailureCode.INCONSISTENT, "level_history", str(refusal)),)
        )
    assert state.hit_points is not None and offer.die is not None
    level = len(state.level_history or ()) + 1
    # An open request was made under ``player_rolls``: its result stays the
    # player's even if the story's dice have changed hands since.
    rolled_by = (
        None
        if method == "fixed"
        else "player" if request is not None else offer.rolled_by
    )
    preview = LevelGain(
        class_record_key=class_record_key,
        level=level,
        class_level=offer.class_level,
        method=method,
        roll=None,
        maximum_from=state.hit_points.maximum,
        maximum_to=None,
        current_hp=state.hit_points.current,
        weapon_mastery=weapon_mastery,
        choose=choose,
        **{k: getattr(picks, k) for k in _PICKS},
    )
    # What the level records does not depend on its die but for the maximum,
    # which ``stated_maximum`` takes from the result: the whole revision gate
    # runs now on the fixed value, before any die, preview or stored request,
    # so a gain is never refused after its die is cast (and again on the
    # gained state at confirmation).
    granted_state, told = advancement.gained(
        index, state, class_record_key, FIXED_GAIN, weapon_mastery, picks
    )
    if companion is not None:
        # The GameMaster's picks before the maximum: an increase may be to
        # Constitution.
        granted_state, chosen = companions_service.level_picked(
            index, granted_state, choose
        )
        told += chosen
    else:
        granted_state, chosen = _gain_picked(index, granted_state, choose)
        told += chosen
    fixed_maximum, _ = sheet_legality.stated_maximum(index, granted_state)
    if fixed_maximum is None:
        failures = proficiency_legality.revision_failures(index, state, granted_state)
        if failures:
            raise InvalidStateError(failures)
    else:
        _judge_revision(
            index,
            state,
            granted_state.model_copy(
                update={
                    "hit_points": state.hit_points.model_copy(
                        update={"maximum": fixed_maximum}
                    )
                }
            ),
        )
    preview = replace(preview, grants=told)
    stored_picks = {
        k: list(v) if isinstance(v, tuple) else v
        for k in _PICKS
        if (v := getattr(picks, k)) not in (None, (), False)
    }
    if method == "rolled" and not confirm:
        return preview
    if rolled_by == "player" and roll is None:
        if request is None:
            _append(
                session,
                story_id,
                stored,
                "pending",
                {
                    "class_record_key": class_record_key,
                    "class_level": offer.class_level,
                    "level": level,
                    "die": offer.die,
                    **(
                        {"weapon_mastery": list(weapon_mastery)}
                        if weapon_mastery
                        else {}
                    ),
                    **stored_picks,
                    **({"choose": list(choose)} if choose else {}),
                    **({"grants": list(told)} if told else {}),
                },
                now=now,
                log=RpgSheetAdvancementORM,
            )
        return preview
    if rolled_by == "player":
        sides = int(offer.die.removeprefix("d"))
        if type(roll) is not int or not 1 <= roll <= sides:
            raise InvalidStateError(
                (
                    StateFailure(
                        FailureCode.INCONSISTENT,
                        "hit_point_gains",
                        f"A {offer.die} shows a whole number from 1 to {sides}.",
                    ),
                )
            )
        gain = HitPointGain(method="rolled", roll=roll)
    elif rolled_by == "server":
        gain = HitPointGain(method="rolled", roll=dice.roll(f"1{offer.die}").chosen)
    else:
        gain = HitPointGain(method="fixed")
    after = advancement.gained_state(
        index, state, class_record_key, gain, weapon_mastery, picks
    )
    if companion is not None:
        after, _ = companions_service.level_picked(index, after, choose)
        if held_preferences := companions_service.preference_problems(after):
            raise InvalidStateError(
                tuple(
                    StateFailure(FailureCode.INCONSISTENT, "level_history", p)
                    for p in held_preferences
                )
            )
    else:
        after, _ = _gain_picked(index, after, choose)
    maximum, failures = sheet_legality.stated_maximum(index, after)
    if maximum is None:
        raise InvalidStateError(failures)
    after = after.model_copy(
        update={"hit_points": state.hit_points.model_copy(update={"maximum": maximum})}
    )
    # A gained level must leave nothing the 2b validator refuses that the
    # sheet did not already carry (a counter, a dice pool, a class level).
    new = set(
        validation.validate_character(index, after)
        + validation.character_readiness(index, after)
    ) - set(
        validation.validate_character(index, state)
        + validation.character_readiness(index, state)
    )
    if new:
        raise InvalidStateError(tuple(sorted(new, key=str)))
    result = replace(preview, roll=gain.roll, maximum_to=maximum)
    if not confirm:
        return result
    revise_character(
        session, stored.sheet_id, after, expected_revision=expected_revision, now=now
    )
    # A first level in a new class records its multiclass grants, and any
    # Weapon Mastery choice; a subclass is recorded on its class, and a
    # Primal Knowledge skill (or an earlier choice's pick moved to it) in its
    # field.
    granted = [
        k
        for k in (
            *proficiency_legality.GRANT_FIELDS,
            "skill_specializations",
            "primal_strength_skills",
            "choices",
            "classes",
            # A companion's level may take a feat and its increases (*choose*).
            "feats",
            "ability_adjustments",
        )
        if getattr(state, k) != getattr(after, k)
        and (k != "classes" or picks.subclass is not None)
    ]
    # Scalars, so kept apart from ``_dump``'s tuples.
    moved = [
        p
        for p in (
            "heroic_inspiration_hidden_reroll",
            "heroic_warrior_hidden_turn",
            "uncanny_metabolism_hidden_initiative",
            "tactical_mind_hidden_fail",
        )
        if getattr(state, p) != getattr(after, p)
    ]
    _append(
        session,
        story_id,
        stored,
        "advanced",
        {
            "class_record_key": class_record_key,
            "level": level,
            "class_level": offer.class_level,
            "hit_point_gain": gain.model_dump(mode="json"),
            "rolled_by": rolled_by,
            "experience_points": state.experience_points,
            **({"picks": stored_picks, "recorded": list(told)} if told else {}),
            "before": {
                "hit_points": _hit_points_json(state),
                "hit_point_dice": _dump(state.hit_point_dice),
                "usage_counters": _dump(state.usage_counters),
                **{k: _dump(getattr(state, k)) for k in granted},
                **{p: getattr(state, p) for p in moved},
            },
            "after": {
                "hit_points": _hit_points_json(after),
                "hit_point_dice": _dump(after.hit_point_dice),
                "usage_counters": _dump(after.usage_counters),
                **{k: _dump(getattr(after, k)) for k in granted},
                **{p: getattr(after, p) for p in moved},
            },
            **({} if companion is None else {"decided": "gamemaster"}),
            **(
                {}
                if not choose
                else (
                    {"choose": list(choose)}
                    if companion is None
                    else {"gamemaster_picks": list(choose)}
                )
            ),
        },
        turn_id=turn_id,
        now=now,
        log=RpgSheetAdvancementORM,
    )
    return result


def _dump(values: tuple[Any, ...] | None) -> list[Any] | None:
    return (
        None
        if values is None
        # ``primal_strength_skills`` holds plain skills, not models.
        else [
            v.value if isinstance(v, Skill) else v.model_dump(mode="json")
            for v in values
        ]
    )


def repair(
    session: Session,
    story_id: UUID,
    evidence: tuple[HitPointGain, ...] | None,
    *,
    expected_revision: int,
    confirm: bool,
    now: str,
    choose: tuple[str, ...] = (),
    remove: tuple[str, ...] = (),
    exchange: tuple[str, ...] | None = None,
    specialization: SkillSpecialization | None = None,
    level_order: tuple[str, ...] | None = None,
    savage_attacker_hidden_hit: Literal["use"] | None = None,
    alert_hidden_initiative: Literal["take_higher"] | None = None,
) -> RepairProposal:
    """Record the *level_order* a multiclass sheet lacks (class record keys,
    character level 1 first; :attr:`SheetReview.order_ask` asks for it),
    supply the evidence the sheet lacks and store the maximum its build
    states, put right the grants its sources determine, and make the
    player's picks (*choose*), removals (*remove*) and Primal Knowledge
    *exchange* (an offered chain's keys: the pick moved to Primal Knowledge,
    each pick moved after it, then the new skill; :attr:`SheetReview.exchanges`
    offers them) or *specialization* (a domain :attr:`SheetReview.specialize`
    offered, or forgoing the choice), each named by a
    :func:`proficiency_legality.grant_key` the review offered. With
    *confirm* false nothing is written: the proposal is what confirming the
    same request at the same revision would do. With no evidence and none
    recorded, the Hit Points stay as stored and only grants change.

    Refused, with nothing written, when the revision the player reviewed is
    no longer current, when an unresolved roll or turn of the story is still
    using the sheet, when a correction already waits for the GameMaster, when
    evidence is offered for levels that already record it, when the maximum
    cannot be established, or when nothing would change.

    *savage_attacker_hidden_hit* is Savage Attacker's hidden-hit preference
    (#231 M2), set as a pick gains the feat (a level's feat choice) and
    refused on any other repair; absent, a hidden hit does not use it.
    *alert_hidden_initiative* is Alert's hidden-Initiative swap preference,
    set the same way; absent, a hidden Initiative neither swaps nor agrees.

    When a recorded reduction would leave the corrected maximum at 0 or less
    (``held`` on the proposal), confirming changes no field of the sheet: it
    records the request and its evidence for the GameMaster, who verifies
    the reduction in the story's next Turn (:func:`settle`). The request
    carries no outcome, so the player neither chooses nor approves one.
    """
    stored, index = _load(session, story_id, now=now)
    if stored.revision != expected_revision:
        raise StaleRevisionError(
            f"the sheet is at revision {stored.revision}, not {expected_revision}"
        )
    if blocking_events(session, {str(story_id)}):
        raise AffectedEventsPendingError(
            "finish the roll or turn in progress before changing the sheet"
        )
    _refuse_while_held(session, story_id, stored)
    state, held, changes, warnings = _full_repair(
        index,
        stored.state,
        evidence,
        choose,
        remove,
        exchange,
        specialization,
        level_order,
    )
    if savage_attacker_hidden_hit is not None:
        if validation.savage_attacker_preference_offered(
            index, stored.state
        ) or not validation.savage_attacker_preference_offered(index, state):
            raise InvalidStateError(
                (
                    StateFailure(
                        FailureCode.INCONSISTENT,
                        "savage_attacker_hidden_hit",
                        "This change gains no Savage Attacker, so it has no "
                        "hidden-hit preference to set.",
                    ),
                )
            )
        state = state.model_copy(
            update={"savage_attacker_hidden_hit": savage_attacker_hidden_hit}
        )
    elif state.savage_attacker_hidden_hit is not None and not (
        validation.savage_attacker_preference_offered(index, state)
    ):
        # The feat removed or replaced: its preference goes with it.
        state = state.model_copy(update={"savage_attacker_hidden_hit": None})
    # #231 M2: Alert's hidden-Initiative swap preference, the same way.
    if alert_hidden_initiative is not None:
        if validation.alert_preference_offered(
            index, stored.state
        ) or not validation.alert_preference_offered(index, state):
            raise InvalidStateError(
                (
                    StateFailure(
                        FailureCode.INCONSISTENT,
                        "alert_hidden_initiative",
                        "This change gains no Alert, so it has no hidden-Initiative "
                        "swap preference to set.",
                    ),
                )
            )
        state = state.model_copy(
            update={"alert_hidden_initiative": alert_hidden_initiative}
        )
    elif state.alert_hidden_initiative is not None and not (
        validation.alert_preference_offered(index, state)
    ):
        state = state.model_copy(update={"alert_hidden_initiative": None})
    # The preview names a feat's preference set with the pick, or cleared.
    for field, (feat, chosen) in _FEAT_PREFERENCES.items():
        if getattr(state, field) != getattr(stored.state, field):
            changes += (
                (f"{feat}: {chosen}",)
                if getattr(state, field) is not None
                else (f"{feat}'s hidden-roll preference cleared: the feat is gone",)
            )
    # Judged by ``_full_repair`` already; read again only to name them.
    unrecorded = advancement.subclass_chosen(
        index,
        stored.state.model_copy(update={"level_history": state.level_history}),
        tuple(k for k in choose if k.startswith(advancement.SUBCLASS_PREFIXES)),
    )[2]
    assert state.hit_points is not None and stored.state.hit_points is not None
    # A repair corrects the maximum, records its evidence or puts right the
    # proficiencies and training; it is not a way to move current Hit Points
    # alone.
    if (
        state.level_history == stored.state.level_history
        and state.hit_point_gains == stored.state.hit_point_gains
        and state.hit_points.maximum == stored.state.hit_points.maximum
        and not changes
    ):
        raise InvalidStateError(
            (
                StateFailure(
                    FailureCode.INCONSISTENT,
                    "hit_points.maximum",
                    "the Hit Point maximum is already the one this build states",
                ),
            )
        )
    if not held:
        # The gate ``revise_character`` applies on confirmation, run on the
        # preview too, so a preview never shows a change its confirmation refuses.
        _judge_revision(index, stored.state, state)
    if confirm and held:
        _append(
            session,
            story_id,
            stored,
            "held",
            {"hit_point_evidence": _evidence_json(evidence)},
            now=now,
        )
    elif confirm:
        revise_character(
            session,
            stored.sheet_id,
            state,
            expected_revision=expected_revision,
            now=now,
        )
    return _proposal(stored.state, state, held, changes, warnings, unrecorded)


def set_primal_strength(
    session: Session,
    story_id: UUID,
    strength: tuple[str, ...],
    *,
    expected_revision: int,
    now: str,
) -> StoredCharacter:
    """Set Primal Knowledge's standing hidden-check preference between
    checks (#231 Owner ruling on hidden checks): *strength* names the
    option's skills (values) whose hidden checks are made with Strength while
    raging; every other keeps its usual ability, and none named is the
    unset default. A hidden check never asks: it reads this as stored.

    Refused, with nothing written: a revision other than the one reviewed;
    a roll or turn of the story in progress, with the same refusal whatever
    it holds, so it reveals no hidden check; a character that has not gained
    the feature; a skill it does not offer, or one named twice; a change
    while a correction waits for the GameMaster (the new revision would
    cancel it). The preference already stored writes nothing."""
    stored, index = _load(session, story_id, now=now)
    if stored.revision != expected_revision:
        raise StaleRevisionError(
            f"the sheet is at revision {stored.revision}, not {expected_revision}"
        )
    if blocking_events(session, {str(story_id)}):
        raise AffectedEventsPendingError(
            "finish the roll or turn in progress before changing the sheet"
        )
    _require_order(stored.state)
    options = validation.primal_strength_options(index, stored.state)
    refused = advancement.strength_refusal(options, strength) or (
        None
        if options
        else "This character has no Primal Knowledge hidden-check preference to set."
    )
    if refused is not None:
        raise InvalidStateError(
            (StateFailure(FailureCode.INCONSISTENT, "primal_strength_skills", refused),)
        )
    chosen = tuple(s for s in options if s.value in strength) or None
    if chosen == stored.state.primal_strength_skills:
        return stored
    _refuse_while_held(session, story_id, stored)
    return revise_character(
        session,
        stored.sheet_id,
        stored.state.model_copy(update={"primal_strength_skills": chosen}),
        expected_revision=expected_revision,
        now=now,
    )


def set_heroic_inspiration_preference(
    session: Session,
    story_id: UUID,
    value: Literal["reroll_natural_1"] | None,
    *,
    expected_revision: int,
    now: str,
) -> StoredCharacter:
    """Set Heroic Inspiration's standing hidden-roll preference for a
    character that got Heroic Inspiration from the GameMaster
    (:func:`heroic_preference_offered`): ``reroll_natural_1`` spends it on a
    hidden D20 Test's natural 1, ``None`` saves it (the default). A hidden roll
    never asks; it reads this as stored.

    Refused, with nothing written, exactly as the Primal Knowledge preference:
    a revision other than the one reviewed; a roll or turn of the story in
    progress (the same answer whatever it holds, so no hidden roll is
    revealed); a character the sheet does not offer it to (a gain source's
    choice is made at setup or advancement); a change while a correction
    waits for the GameMaster. The preference already stored writes nothing."""
    stored, index = _load(session, story_id, now=now)
    if stored.revision != expected_revision:
        raise StaleRevisionError(
            f"the sheet is at revision {stored.revision}, not {expected_revision}"
        )
    if blocking_events(session, {str(story_id)}):
        raise AffectedEventsPendingError(
            "finish the roll or turn in progress before changing the sheet"
        )
    _require_order(stored.state)
    if not heroic_preference_offered(session, story_id, index, stored):
        raise InvalidStateError(
            (
                StateFailure(
                    FailureCode.INCONSISTENT,
                    "heroic_inspiration_hidden_reroll",
                    "This sheet offers no Heroic Inspiration hidden-roll "
                    "preference to set.",
                ),
            )
        )
    if stored.state.heroic_inspiration_hidden_reroll == value:
        return stored
    _refuse_while_held(session, story_id, stored)
    return revise_character(
        session,
        stored.sheet_id,
        stored.state.model_copy(update={"heroic_inspiration_hidden_reroll": value}),
        expected_revision=expected_revision,
        now=now,
    )


def set_base_armor_class(
    session: Session,
    story_id: UUID,
    choice: str,
    *,
    expected_revision: int,
    now: str,
) -> StoredCharacter:
    """Record which base AC calculation the character uses (``playing-the-
    game.md`` "Only One Base AC": the player's own choice), between rolls:
    *choice* is one of :func:`armor_class_legality.choices`: a typed
    alternative's, or the ordinary base where the recorded choice fails (an
    invented or unjudgeable one: its repair). The sheet's ``base_armor_class``
    is its owner; incoming attacks read it, and with none recorded where the
    calculations differ they refuse before any die. Nothing asks at the
    attack, so no attack, hidden or not, is revealed.

    Refused, with nothing written, exactly as the Primal Knowledge preference:
    a revision other than the one reviewed; a roll or turn of the story in
    progress (the same answer whatever it holds); a character with no
    alternative base AC, or a choice it does not offer; a change while a
    correction waits for the GameMaster. The choice already stored writes
    nothing."""
    stored, index = _load(session, story_id, now=now)
    if stored.revision != expected_revision:
        raise StaleRevisionError(
            f"the sheet is at revision {stored.revision}, not {expected_revision}"
        )
    if blocking_events(session, {str(story_id)}):
        raise AffectedEventsPendingError(
            "finish the roll or turn in progress before changing the sheet"
        )
    _require_order(stored.state)
    options = armor_class_legality.choices(index, stored.state)
    if choice not in options:
        raise InvalidStateError(
            (
                StateFailure(
                    FailureCode.INCONSISTENT,
                    "base_armor_class",
                    (
                        f"{choice!r} is not a base Armor Class this character can use."
                        if options
                        else "This character has no other base Armor Class to choose."
                    ),
                ),
            )
        )
    if validation.base_armor_class_choice(stored.state) == choice:
        return stored
    _refuse_while_held(session, story_id, stored)
    return revise_character(
        session,
        stored.sheet_id,
        stored.state.model_copy(
            update={"base_armor_class": validation.base_armor_class_of(choice)}
        ),
        expected_revision=expected_revision,
        now=now,
    )
