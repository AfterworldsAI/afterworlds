"""Bounded d20 Rules System Adapter — CRD Issues 15, 2b and 15c.

This is a hand-authored, bounded d20 adapter.  It covers modifier assembly,
code-verified DC lookup, degree-of-success calculation, advantage/disadvantage,
roll-authorship invariant enforcement, and sheet-effect derivation.

Boundaries:
- d20-specific concepts (DC, AC, proficiency, saving throws, ability scores,
  advantage/disadvantage) live HERE, not in generic adjudication code.
- Backend (shown/hidden) rolls run only through the CRD Issue 15c capability
  manifest: :meth:`require_supported` and :meth:`resolve_roll` validate the
  proposal's roster operation and admitted identity, certify the operation
  against the character's exact binding (:mod:`.capability`) and derive every
  number from typed authority (:mod:`.checks`). Anything else refuses with a
  typed :class:`~afterworlds.pipeline.rpg.capability.AdjudicationRefusal`; no
  backend roll resolves ``undetermined``.
- Player-rolled dice (CRD Issue 15b): the same operations run whoever rolls.
  Each die is a described request (:func:`.dice.request`); an
  action-resolution sequence decides whether the Sojourner or the backend
  rolls it and persists it as a structured instruction. The legacy
  total-only announce/consume methods and their label-based assembler are
  retired (ADR-015b Group 9).
- ``gm_cheating=off`` is enforced at record creation time: the record is the
  immutable source of truth; Writer prose cannot change it.
- Roll-authorship is code-enforced: the adapter, not the model, produces
  DiceResult and total values.
"""

from __future__ import annotations

import hashlib
import json
from typing import TYPE_CHECKING, Any, Literal
from uuid import UUID

from afterworlds.ingestion.mechanical.representation import ConditionKind
from afterworlds.models.dnd5e_state import SubjectReference, TurnCoordination
from afterworlds.models.enums import RollVisibility
from afterworlds.models.rpg import (
    CreatureMoveRef,
    EncounterEvent,
    ReactionRef,
    ReadySelection,
    ResolvedAdjudicationRecord,
    RollProposal,
    SheetEffect,
    SubjectRef,
    TurnEdge,
    WriterAdjudicationView,
)
from afterworlds.pipeline.rpg import (
    attacks,
    burning,
    champion,
    channel_divinity,
    checks,
    contests,
    created_turns,
    creature_attacks,
    creature_effects,
    creature_types,
    damage,
    dodge,
    don_doff,
    encounters,
    everyday,
    familiars,
    gear_use,
    grapple_ops,
    hazards,
    hide,
    item_grant,
    lifecycle,
    light,
    martial,
    mastery,
    metabolism,
    open_maximum,
    orc,
    prose_holds,
    purchase,
    rage,
    recovery,
    rerolls,
    rest,
    rest_marks,
    riders,
    species_traits,
    tactical,
    thrown,
    troll_limbs,
)
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    Operation,
    RefusalKind,
    certify,
)
from afterworlds.services.dnd5e_state.turn import (
    TurnCharacter,
    TurnCreature,
    with_effects,
)

_Outcome = Literal[
    "success", "failure", "critical_success", "critical_failure", "undetermined"
]

_EDGES = (Operation.BEGIN_TURN.value, Operation.END_TURN.value)
#: Regaining Hit Points by a feature or an item (#231 M2 D4, :mod:`.recovery`).
_RECOVERY = (
    Operation.SECOND_WIND.value,
    Operation.LAY_ON_HANDS.value,
    Operation.HEALING_ITEM.value,
)
#: Encounter operations (issue #211 M2): the coordination's encounter state.
_ENCOUNTER = (
    Operation.START_ENCOUNTER.value,
    Operation.END_ENCOUNTER.value,
    Operation.LEAVE_ENCOUNTER.value,
    Operation.JOIN_ENCOUNTER.value,
)
#: Those that roll Initiative and may admit a newcomer (CRD Issue 15d).
_ENTRY = (Operation.START_ENCOUNTER.value, Operation.JOIN_ENCOUNTER.value)
_ATTESTATIONS = (Operation.STABLE_RECOVERY.value, Operation.KNOCKOUT_RECOVERY.value)
#: Operations whose validity turns on a subject's zero-HP lifecycle state.
_LIFECYCLE = (Operation.STABILIZE.value, *_ATTESTATIONS)


def _refuse_turn_start_features(subject: object) -> None:
    """Refuse, before any die, a turn start that an untyped character feature
    would change (CRD Issue 15d AC1, #231 M1): Heroic Rally's healing, when
    its holder is Bloodied with at least 1 Hit Point. Typed (C24), it is
    executed by :func:`.champion.begin` instead."""
    champion.refuse_untyped_rally(subject)
    refuse_superior_defense(subject)


#: Monk 18 (classes.md:5173): "At the start of your turn, you can expend 3
#: Focus Points to bolster yourself against harm for 1 minute or until you
#: have the Incapacitated condition." C24 types none of it.
SUPERIOR_DEFENSE = "classes.monk.superior_defense"
_SUPERIOR_DEFENSE_COST = 3


def refuse_superior_defense(subject: object) -> None:
    """Refuse, before any die, a turn start whose character could activate
    Superior Defense (#231 M1): it holds the feature, is not Incapacitated
    (which would end it at once) and has 3 Focus Points left, or a Focus
    counter this cannot read. The option is the player's; no route offers
    it, and starting the turn without it would play a wrong turn."""
    from afterworlds.pipeline.rpg.conditions import effective
    from afterworlds.pipeline.rpg.saves import _held_keys

    if not isinstance(subject, TurnCharacter) or subject.index is None:
        return
    state = subject.stored.state
    if SUPERIOR_DEFENSE not in _held_keys(subject, subject.index, frozenset()):
        return
    if any(
        e.condition is ConditionKind.INCAPACITATED
        for e in effective(subject, subject.index)
    ):
        return
    focus = [
        c
        for c in state.usage_counters or ()
        if c.entitlement_key == "focus_points" and c.item_id is None
    ]
    if (
        len(focus) == 1
        and focus[0].maximum is not None
        and focus[0].maximum - focus[0].expended < _SUPERIOR_DEFENSE_COST
    ):
        return
    raise AdjudicationRefusal(
        RefusalKind.UNSUPPORTED_CAPABILITY,
        f"{SUPERIOR_DEFENSE} can be activated as this turn begins (3 Focus Points) "
        "and is not executable here",
    )


def _edge_subject(
    proposal: RollProposal,
    character: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
) -> TurnSubject:
    """The subject an actor-turn edge names, read for this turn, and the
    edge operation certified under its binding."""
    ref = proposal.subject
    if ref is None:
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION, f"{proposal.operation} names no subject"
        )
    key = (ref.kind, str(ref.subject_id))
    subject = (
        character
        if key == ("character", str(character.subject_id))
        else subjects.get(key)
    )
    if subject is None or subject.index is None:
        raise AdjudicationRefusal(
            RefusalKind.MISSING_STATE, f"{ref.kind} {ref.subject_id} was not read"
        )
    certify(Operation(proposal.operation or ""), subject.index)
    familiars.require_present(subject)
    if proposal.operation == Operation.BEGIN_TURN.value:
        # #231 M1: a steed's turn is its own only unridden or after an
        # Incapacitated creator, as it stands now.
        created_turns.own_turn(
            ref, subject, (character, *subjects.values()), proposal.riding
        )
    elif proposal.riding:
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION, "riding is named only for begin_turn"
        )
    return subject


def _expired(
    proposal: RollProposal,
    character: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
    coordination: TurnCoordination | None,
) -> tuple[SheetEffect, ...]:
    """What an actor-turn edge ends on any subject the turn read: every
    turn-bounded effect and condition due at it (contract G2), on the turn
    *coordination* holds active. Certain, whatever the edge's dice."""
    kind = "begin" if proposal.operation == Operation.BEGIN_TURN.value else "end"
    ref = mastery.reference(_edge_subject(proposal, character, subjects))
    active = coordination.active if coordination is not None else None
    instance = active.instance if active is not None else 0
    return tuple(
        e
        for holder in (character, *subjects.values())
        for e in mastery.expiring(holder, kind, ref, instance)
    )


def _decline_subject(
    proposal: RollProposal,
    character: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
) -> SubjectRef:
    """The reactor a ``decline_reaction`` names, read for this turn, with the
    operation certified under its binding. It names a trigger and nothing
    else: whether that trigger is on offer is the service's check."""
    if proposal.reaction_to is None:
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION, "decline_reaction names no trigger"
        )
    if any(
        getattr(proposal, name) is not None
        for name in (
            "weapon_attack",
            "creature_attack",
            "creature_save_effect",
            "contest",
            "encounter",
        )
    ):
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION,
            "decline_reaction names its reactor and trigger only",
        )
    _edge_subject(proposal, character, subjects)
    assert proposal.subject is not None
    return proposal.subject


def _move_subject(
    proposal: RollProposal,
    subjects: dict[tuple[str, str], TurnSubject],
    character: TurnCharacter | None = None,
) -> TurnCreature | TurnCharacter:
    """The creature a ``creature_move`` moves, read for this turn, with the
    operation certified under its binding (issue #211 M2b3c1). Its route is
    the service's to plan on the map. #231 M2 (K-08): or the classed
    companion its ``actor`` names, moving itself (*character*, or read)."""
    sel = proposal.creature_move
    if sel is None:
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION, "creature_move names no move"
        )
    if proposal.subject is not None or any(
        getattr(proposal, name) is not None
        for name in (
            "weapon_attack",
            "creature_attack",
            "creature_save_effect",
            "contest",
            "encounter",
        )
    ):
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION,
            "creature_move names its mover and route only",
        )
    actor = proposal.actor
    if (
        sel.mover.kind == "character"
        and actor is not None
        and (actor.kind, actor.subject_id) == ("character", sel.mover.subject_id)
    ):
        found = (
            character
            if character is not None and character.subject_id == actor.subject_id
            else subjects.get(("character", str(actor.subject_id)))
        )
        if (
            isinstance(found, TurnCharacter)
            and found.zero_hit_point_treatment is not None
            and found.index is not None
        ):
            certify(Operation.CREATURE_MOVE, found.index)
            return found
    creature = subjects.get((sel.mover.kind, str(sel.mover.subject_id)))
    if sel.mover.kind != "creature" or not isinstance(creature, TurnCreature):
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION,
            "creature_move moves a creature the GameMaster controls; the "
            "Sojourner moves on the map",
        )
    if creature.index is None:
        raise AdjudicationRefusal(
            RefusalKind.MISSING_STATE, f"creature {sel.mover.subject_id} was not read"
        )
    certify(Operation.CREATURE_MOVE, creature.index)
    familiars.require_present(creature)
    return creature


_OTHER_SELECTIONS = (
    "weapon_attack",
    "creature_attack",
    "creature_save_effect",
    "contest",
    "encounter",
    "creature_move",
    "subject",
)


def _ready_selection(
    proposal: RollProposal,
    character: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
) -> None:
    """A ``ready`` (issue #211 M2c, ADR-015b 15b-38, 15b-43): the acting
    character readies a weapon attack with a weapon it carries, or shutting
    a door; a creature the GameMaster controls (its ``holder``) readies one
    of its printed attacks. Squares and door are checked on the map by the
    service, and the action it costs by the economy."""
    sel = proposal.ready
    if sel is None:
        raise AdjudicationRefusal(RefusalKind.INVALID_SELECTION, "ready names no Ready")
    if proposal.reaction_to is not None or any(
        getattr(proposal, name) is not None for name in _OTHER_SELECTIONS
    ):
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION,
            "ready names its trigger and response only",
        )
    if character.index is None:
        raise AdjudicationRefusal(
            RefusalKind.MISSING_STATE, "the acting character was not read"
        )
    if sel.holder is not None:
        _creature_ready(sel, subjects)
        certify(Operation.READY, character.index)
        return
    if sel.by is not None and sel.by.kind != "creature":
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION,
            "a Ready's trigger names a creature the GameMaster controls",
        )
    certify(Operation.READY, character.index)
    if sel.weapon_item_id is not None:
        from afterworlds.pipeline.rpg.creature_moves import (
            readied_fires,
            readied_reach,
        )

        try:
            readied_reach(character, sel.weapon_item_id)
            fires = readied_fires(character, sel.weapon_item_id)
        except LookupError as exc:
            raise AdjudicationRefusal(
                RefusalKind.INVALID_SELECTION,
                f"the readied attack's weapon: {exc}",
            ) from exc
        if not fires:
            raise AdjudicationRefusal(
                RefusalKind.INVALID_SELECTION,
                "the readied attack's weapon has no ammunition left to fire",
            )


def _creature_ready(
    sel: ReadySelection, subjects: dict[tuple[str, str], TurnSubject]
) -> None:
    """A creature's Ready (issue #211 M2c): one of its printed attacks that
    an Opportunity Attack could be made with, melee or ranged, executed
    here with a use left, or shutting a door; and a trigger naming someone
    other than itself."""
    from afterworlds.pipeline.rpg.reactions import readied_entry

    assert sel.holder is not None  # noqa: S101 — the caller checked
    holder = subjects.get((sel.holder.kind, str(sel.holder.subject_id)))
    if not isinstance(holder, TurnCreature):
        raise AdjudicationRefusal(
            RefusalKind.MISSING_STATE, "the creature holding the Ready was not read"
        )
    if sel.by is not None and sel.by == sel.holder:
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION,
            "a creature's Ready is set off by someone other than itself",
        )
    if sel.response == "close_door":
        return  # the door is checked on the map, its reach when it fires
    assert sel.entry is not None  # noqa: S101 — the selection validated it
    readied_entry(holder, sel.entry)


def _door_selection(
    proposal: RollProposal,
    character: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject] | None = None,
) -> SubjectRef | None:
    """A ``close_door``: only the readied response the service offers on the
    creature move before it, or a creature's readied door the Sojourner's
    move sets off, naming that creature (issue #211 M2c). Returns the
    creature, or ``None`` for the Sojourner's character."""
    from afterworlds.pipeline.rpg.reactions import READY_PREFIX

    if proposal.subject is not None:
        return _creature_door(proposal, character, subjects or {})
    if proposal.reaction_to is None or not proposal.reaction_to.startswith(
        READY_PREFIX
    ):
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION,
            "close_door is the response of the Sojourner's Ready, offered right "
            "after the creature move that sets it off",
        )
    if proposal.ready is not None or any(
        getattr(proposal, name) is not None for name in _OTHER_SELECTIONS
    ):
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION,
            "close_door names the Ready's trigger only",
        )
    if character.index is None:
        raise AdjudicationRefusal(
            RefusalKind.MISSING_STATE, "the acting character was not read"
        )
    certify(Operation.CLOSE_DOOR, character.index)
    return None


def _creature_door(
    proposal: RollProposal,
    character: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
) -> SubjectRef:
    """A creature's readied door, shut on the Sojourner's move (issue #211
    M2c): it names the creature and the trigger and nothing else. Whether
    that trigger is on offer is the service's check."""
    from afterworlds.pipeline.rpg.reactions import READY_PREFIX

    subject = proposal.subject
    assert subject is not None  # noqa: S101 — the caller checked
    if proposal.reaction_to is None or not proposal.reaction_to.startswith(
        READY_PREFIX
    ):
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION,
            "a creature's close_door answers the trigger of its readied door",
        )
    if proposal.ready is not None or any(
        getattr(proposal, name) is not None
        for name in _OTHER_SELECTIONS
        if name != "subject"
    ):
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION,
            "a creature's close_door names the creature and its trigger only",
        )
    if subject.kind != "creature" or not isinstance(
        subjects.get((subject.kind, str(subject.subject_id))), TurnCreature
    ):
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION,
            "a close_door naming a subject names the creature whose readied "
            "door it is",
        )
    if character.index is None:
        raise AdjudicationRefusal(
            RefusalKind.MISSING_STATE, "the acting character was not read"
        )
    certify(Operation.CLOSE_DOOR, character.index)
    return subject


def _initiative_stops(
    rollers: tuple[SubjectRef, ...],
    character: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
    hidden: bool = False,
) -> tuple[SheetEffect, ...]:
    """Rolling Initiative stops each roller's running rest (CRD Issue 15d,
    ``rules-glossary.md``:1045, :1289), recorded with the roll itself; the
    acting character's Persistent Rage regain may wait on that rest."""
    out: list[SheetEffect] = []
    for ref in rollers:
        me = ref.kind == "character" and ref.subject_id == character.subject_id
        subject = character if me else subjects.get((ref.kind, str(ref.subject_id)))
        # #231 M2 (A-14): each character roller's regain waits on its own rest.
        waits = (
            rage.regain_waits(subject, hidden)
            if isinstance(subject, TurnCharacter)
            else None
        )
        # #231 M2: Uncanny Metabolism waits on the same settlement.
        fed = (
            metabolism.waits(subject, hidden)
            if isinstance(subject, TurnCharacter)
            else None
        )
        out += rest_marks.stopped(
            subject, "rolling_initiative", regain_waits=waits, metabolism_waits=fed
        )
    return tuple(out)


#: What may still run while the acting character's Persistent Rage question
#: waits on its rest's settlement: the settlement itself, turn edges and
#: their automatic consequences, creatures' operations and encounter
#: bookkeeping (a ``start_encounter`` only without the character).
_BEFORE_SETTLEMENT = frozenset(
    o.value
    for o in (
        Operation.REST,
        Operation.BEGIN_TURN,
        Operation.END_TURN,
        Operation.DEATH_SAVING_THROW,
        Operation.STABLE_RECOVERY,
        Operation.KNOCKOUT_RECOVERY,
        Operation.CREATURE_ATTACK,
        Operation.CREATURE_SAVE_EFFECT,
        Operation.CREATURE_SPECIES,
        Operation.CREATURE_MOVE,
        Operation.START_ENCOUNTER,
        Operation.JOIN_ENCOUNTER,
        Operation.LEAVE_ENCOUNTER,
        Operation.END_ENCOUNTER,
    )
)


def _settle_first(proposal: RollProposal, character: TurnCharacter) -> None:
    """While the player's Persistent Rage question waits on a rest's
    settlement (``regain_waits: ask``), the character's own later actions
    and Initiative wait too: the answer is given before any later result is
    seen (CRD Issue 15d, #231). Same Turn (the Initiative's preview marks the
    rest) or a later one. The refusal is the GameMaster's and names no roll."""
    anchors = getattr(character.stored.state, "rest_anchors", None)
    episode = anchors.episode if anchors is not None else None
    # #231 M2: Uncanny Metabolism's question waits the same way.
    if episode is None or "ask" not in (episode.regain_waits, episode.metabolism_waits):
        return
    operation = proposal.operation or ""
    selection = proposal.encounter
    mine = selection is not None and any(
        c.kind == "character" and c.subject_id == character.subject_id
        for c in selection.combatants
    )
    if operation in _BEFORE_SETTLEMENT and not (
        operation == Operation.START_ENCOUNTER.value and mine
    ):
        return
    raise AdjudicationRefusal(
        RefusalKind.INVALID_SELECTION,
        f"rest {episode.instance_id}'s interruption is unsettled and the "
        "character's choice waits on it: settle it first (rest_step: "
        "interrupt), then the character acts",
    )


def _persistent_rage(
    character: TurnCharacter, dice: object, provenance: str, hidden: bool
) -> tuple[tuple[SheetEffect, ...], str]:
    """Persistent Rage's regain as the character rolls Initiative (CRD Issue
    15d), recorded in the roll's provenance when it was due. A hidden roll
    asks nothing: the standing preference decides."""
    effects, record = rage.initiative_regain(character, dice, hidden)
    # #231 M2: Uncanny Metabolism as the same roll is made (recovery lane).
    used, metabolized = metabolism.on_initiative(character, dice, hidden)
    found = {
        k: v
        for k, v in (("persistent_rage", record), ("uncanny_metabolism", metabolized))
        if v is not None
    }
    if not found:
        return (), provenance
    return (*effects, *used), json.dumps(
        {**json.loads(provenance), **found}, sort_keys=True
    )


def _title(key: str) -> str:
    return key.rsplit(".", 1)[-1].replace("_", " ").capitalize()


#: The public name of each operation that names nothing more specific.
_OPERATION_LABELS = {
    Operation.BEGIN_TURN.value: "Turn begins",
    Operation.END_TURN.value: "Turn ends",
    Operation.INITIATIVE.value: "Initiative",
    Operation.START_ENCOUNTER.value: "Combat begins",
    Operation.END_ENCOUNTER.value: "Combat ends",
    Operation.LEAVE_ENCOUNTER.value: "Leaves combat",
    Operation.JOIN_ENCOUNTER.value: "Joins combat",
    Operation.STABLE_RECOVERY.value: "Recovery",
    Operation.KNOCKOUT_RECOVERY.value: "Recovery",
    Operation.DEATH_SAVING_THROW.value: "Death saving throw",
    Operation.CREATURE_SPECIES.value: "Species noted",
    Operation.DECLINE_REACTION.value: "Holds back",
    Operation.CREATURE_MOVE.value: "Moves",
    Operation.READY.value: "Readies an action",
    Operation.CLOSE_DOOR.value: "Shuts the door",
    Operation.SECOND_WIND.value: "Second Wind",
    Operation.LAY_ON_HANDS.value: "Lay on Hands",
    Operation.HEALING_ITEM.value: "Healing",
    Operation.ACTION_SURGE.value: "Action Surge",
    Operation.ESCAPE_GRAPPLE.value: "Escapes a grapple",
    Operation.RELEASE_GRAPPLE.value: "Releases a grapple",
    Operation.HELP.value: "Helps",
    Operation.DODGE.value: "Dodges",
    Operation.DON_DOFF.value: "Armor",
    Operation.ITEM_GRANT.value: "Gear received",
    Operation.PURCHASE.value: "Purchase",
    Operation.LIGHT_SOURCE.value: "Light",
    Operation.THROWN_ITEM.value: "Thrown item",
    Operation.BURNING.value: "Burning put out",
    Operation.GEAR_USE.value: "Gear used",
    Operation.HAZARD.value: "Hazard",
    Operation.SPECIES_TRAIT.value: "Species trait",
    Operation.BREATH_WEAPON.value: "Breath Weapon",
    # The GameMaster's award (pipeline/rpg/inspiration.py): no operation.
    "heroic_inspiration_award": "Heroic Inspiration",
}


def public_label(record: ResolvedAdjudicationRecord) -> str:
    """A visibility-safe label for the Writer, derived in code from the
    record's operation and its admitted identities (CRD Issue 15c).

    The GameMaster's ``check_label`` is free text written after seeing hidden
    state, so it stays backend-only (the audit row): a public label never
    carries it.
    """
    provenance = json.loads(record.modifiers_json)
    operation = provenance.get("operation", "")
    if operation in _OPERATION_LABELS:
        return _OPERATION_LABELS[operation]
    if operation == Operation.CHANNEL_DIVINITY.value:
        return channel_divinity.label(provenance)
    if operation == Operation.RAGE.value:
        mode = provenance.get("rage")
        if mode == "elapsed":
            return "Rage ends" if provenance.get("result") == "ended" else "Raging"
        if mode == "elect":
            return "Rage choice"
        return "Rages" if mode == "enter" else "Keeps raging"
    if operation == Operation.REST.value:
        name = "Short Rest" if provenance.get("rest") == "short_rest" else "Long Rest"
        subject = provenance.get("subject")
        if subject is not None:
            # Not the character's: the Writer must not narrate it resting.
            whose = "companion" if subject.get("companion") else "creature"
            name = f"A {whose}'s {name}"
        suffix = {
            "start": " begins",
            "interrupt": " interrupted",
            "resume": " resumed",
            "abandon": " abandoned",
        }
        return name + suffix.get(provenance.get("step", "finish"), "")
    if operation == Operation.WEAPON_ATTACK.value:
        return f"{_title(provenance.get('weapon', 'weapon'))} attack"
    if operation in (
        Operation.CREATURE_ATTACK.value,
        Operation.CREATURE_SAVE_EFFECT.value,
    ):
        return str(provenance.get("entry", "Attack"))
    if provenance.get("first_aid"):
        return "First aid"
    skill, ability = provenance.get("skill"), provenance.get("ability")
    if skill:
        return f"{_title(str(ability))} ({_title(str(skill))}) check"
    if ability:
        return f"{_title(str(ability))} check"
    return "Check"


_RESPONSES = {
    "resistance": "Resistance",
    "immunity": "Immunity",
    "vulnerability": "Vulnerability",
}


#: Outcomes the Hit Points line alone would hide: ``→ 0`` reads the same for
#: a drop to Unconscious and for a death.
_OWN_OUTCOMES = {
    "unconscious_and_dying": "You drop to 0 Hit Points and fall Unconscious.",
    "died": "You die.",
    "died_massive_damage": "You die.",
    "died_by_attack": "You die.",
}


def _own_hits(
    record: ResolvedAdjudicationRecord, actor: UUID | None
) -> list[dict[str, Any]]:
    """The acting character's hits in *record*, in order: only a character's
    hit carries ``character_id`` (:mod:`.damage`), so an ally's or a
    creature's never matches. No *actor*: none (nothing may be "you")."""
    hits: list[dict[str, Any]] = []

    def walk(node: object) -> None:
        if isinstance(node, dict):
            if "taken" in node and node.get("character_id") == str(actor):
                hits.append(node)
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    if actor is not None:
        walk(json.loads(record.modifiers_json))
    return hits


_TEMP = "temporary_hit_points_before"


def _own_effects(
    record: ResolvedAdjudicationRecord, actor: UUID, target: str
) -> list[Any]:
    return [
        json.loads(e.value_json)
        for e in record.sheet_effects
        if e.target == target and e.operation == "set"
        # An unset subject is the acting character (``SheetEffect``).
        and e.subject_kind in (None, "character") and e.subject_id in (None, actor)
    ]


def own_hit_points(record: ResolvedAdjudicationRecord, actor: UUID | None) -> list[str]:
    """The acting character's Hit Points before and after *record*'s hits,
    and its temporary Hit Points where a hit spent them; ``[]`` if it took
    no hit."""
    hits = _own_hits(record, actor)
    if not hits or actor is None:
        return []
    before = hits[0]["hit_points_before"]
    afters = _own_effects(record, actor, "current_hp")
    lines = [f"Your Hit Points: {before} → {afters[-1] if afters else before}."]
    temporary = _own_effects(record, actor, "temporary_hp")
    was = next((h[_TEMP] for h in hits if _TEMP in h), None)
    if temporary and was is not None:
        lines.append(f"Your temporary Hit Points: {was} → {temporary[-1]}.")
    return lines


def own_damage(record: ResolvedAdjudicationRecord, actor: UUID | None) -> list[str]:
    """The acting character's damage in a shown *record*: each hit as rolled
    (before any save halved it) and as taken, the damage responses applied,
    then its Hit Points before and after. Another character's hit and a
    creature's damage and Hit Points never appear here."""
    from afterworlds.pipeline.rpg.hit_defense import _NAMES

    hits = _own_hits(record, actor)
    # #231 M2: a taken Uncanny Dodge or Deflect Attacks cut the attack's one
    # hit before the damage step, whose ``rolled`` is then what was left.
    defense = json.loads(record.modifiers_json).get("hit_defense") or {}
    cut = defense if "reduction" in defense and len(hits) == 1 else None
    lines = []
    for hit in hits:
        applied = dict.fromkeys(_RESPONSES[r] for r in hit["responses"])
        how = [f"rolled {hit.get('rolled_before_save', hit['rolled'])}"]
        if cut is not None:
            how = [
                f"rolled {cut['before']}",
                f"{_NAMES[cut['feature']]} reduced it by {cut['reduction']} "
                f"to {cut['after']}",
            ]
        if "rolled_before_save" in hit:
            how.append(f"halved to {hit['rolled']}")
        how += [f"{r} applied" for r in applied]
        lines.append(f"You took {hit['taken']} damage ({'; '.join(how)}).")
        if hit["outcome"] in _OWN_OUTCOMES:
            lines.append(_OWN_OUTCOMES[hit["outcome"]])
    lines += own_hit_points(record, actor)
    if actor is not None and hits and hits[-1]["outcome"] == "death_save_failure":
        deaths = _own_effects(record, actor, "death_state")
        if deaths:
            lines.append(f"Death Saving Throw failures: {deaths[-1]['failures']}.")
    return lines


def _sees_in_gray(record: ResolvedAdjudicationRecord) -> bool:
    """Whether a character (the hero or a companion) saw this attack's other
    subject by Darkvision in Darkness (:mod:`.vision`'s ``sight`` record);
    a creature's sight is never typed so never gray here."""
    sight = json.loads(record.modifiers_json).get("sight") or {}
    return any(
        side.get("gray") and side.get("observer", {}).get("kind") == "character"
        for side in sight.values()
        if isinstance(side, dict)
    )


def _off_map_move(record: ResolvedAdjudicationRecord) -> str:
    """#231 M2 AC3: a Fighter's half-Speed move taken off the map, told to
    the Writer (a mapped one is the movement ledger's); else ``""``."""
    from afterworlds.pipeline.rpg import athlete

    found = athlete.taken(record)
    if found is None:
        return ""
    feature, moved = found
    if moved.get("result") != "moved" or not moved.get("off_map"):
        return ""
    return (
        f". {feature.name}: they move up to {moved['up_to_ft']} feet without "
        "provoking Opportunity Attacks"
    )


def _with_damage(
    summary: str, record: ResolvedAdjudicationRecord, actor: UUID | None
) -> str:
    lines = own_damage(record, actor)
    return f"{summary.rstrip('.')}. {' '.join(lines)}" if lines else summary


def initiative_line(
    record: ResolvedAdjudicationRecord, actor: UUID | None = None
) -> str | None:
    """A shown start or join's Initiative as the party saw it: each seen roll
    and, for a start, the acting order. Unseen combatants are left out
    entirely, and a creature is named only by the name it entered under. A
    join's order also holds earlier combatants whose seen or unseen standing
    this record does not carry, so a join shows its own rolls only.

    Only the hero is "you"; a companion is told by the public name its start
    recorded (#231 M2). A record from before that names none: a character
    other than *actor* (the hero's sheet id) is "a companion"."""
    event = record.encounter_event
    if event is None or event.kind not in ("start", "join"):
        return None
    facts = json.loads(record.modifiers_json)
    names = {f"creature:{a['subject_id']}": a["name"] for a in facts["admitted"]}
    names |= {
        f"character:{c['subject_id']}": c["name"] for c in facts.get("companions", ())
    }
    unseen = {
        f"{m['kind']}:{m['subject_id']}"
        for r in facts["rolls"]
        if r["unseen"]
        for m in r["members"]
    } | {
        f"{p['member']['kind']}:{p['member']['subject_id']}"
        for p in facts.get("placed", ())
        if p["unseen"]
    }

    def who(ref: dict[str, str]) -> str:
        key = f"{ref['kind']}:{ref['subject_id']}"
        if ref["kind"] == "character":
            if key in names:
                return str(names[key])
            mine = actor is None or ref["subject_id"] == str(actor)
            return "you" if mine else "a companion"
        return str(names.get(key, "another creature"))

    rolled = [
        f"{who(m)} {r['total']}"
        for r in facts["rolls"]
        if not r["unseen"]
        for m in r["members"]
    ]
    if not rolled:
        return None
    line = f"{public_label(record)}. Initiative: {', '.join(rolled)}."
    if event.kind == "start":
        acting = [
            f"{who(p['subject'])} ({p['total']})"
            for p in facts["order"]
            if f"{p['subject']['kind']}:{p['subject']['subject_id']}" not in unseen
        ]
        line += f" Acting order: {', '.join(acting)}."
    return line


if TYPE_CHECKING:
    from afterworlds.models.rules_package import ActiveRuleSlice
    from afterworlds.pipeline.rpg.dice import DiceService
    from afterworlds.services.dnd5e_state.turn import TurnSubject


def context_hash(character: TurnCharacter) -> str:
    """A short hash of the exact state a roll was announced against.

    Covers the state revision and its exact binding, so any recorded change
    between announce and consume is detectable.
    """
    stored = character.stored
    payload = {
        "sheet_id": str(stored.sheet_id),
        "revision": stored.revision,
        "binding": stored.binding.model_dump(mode="json"),
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:16]


class D20RulesSystemAdapter:
    """Hand-authored bounded d20 Rules System Adapter.

    Constructs deterministic modifier breakdowns, verifies DCs from rule
    slices, computes outcomes, and builds
    ``ResolvedAdjudicationRecord`` instances.

    Returns ``outcome="undetermined"`` when mechanics are outside the
    supported boundary rather than inventing a result.
    """

    def is_adjudicable(self, character: TurnCharacter) -> bool:
        """True when the character's recorded state is ready for its binding.

        Readiness is completeness of recorded inputs, not legality.
        """
        return character.ready

    def require_supported(
        self,
        proposal: RollProposal,
        character: TurnCharacter,
        subjects: dict[tuple[str, str], TurnSubject] | None = None,
        coordination: TurnCoordination | None = None,
    ) -> None:
        """Raise a typed refusal unless *proposal* can run as a backend roll.

        Pure: no dice, pending roll or record. Callers check every proposal of
        a turn before any of them has an effect. *coordination*: the Turn's as
        this proposal finds it (a creature's damage reads whether its target's
        Reaction is spent).
        """
        _settle_first(proposal, character)
        if proposal.reaction_to is not None and proposal.operation not in (
            Operation.CREATURE_ATTACK.value,
            Operation.DECLINE_REACTION.value,
            Operation.WEAPON_ATTACK.value,
            Operation.CLOSE_DOOR.value,
        ):
            raise AdjudicationRefusal(
                RefusalKind.INVALID_SELECTION,
                f"{proposal.operation} is not a Reaction decision",
            )
        if proposal.aid_item_id is not None and proposal.operation not in {
            o.value for o in checks.CHECK_OPERATIONS
        }:
            # #231 M2 gear: named on a check only, never silently dropped.
            raise AdjudicationRefusal(
                RefusalKind.INVALID_SELECTION,
                f"aid_item_id is named only on a check, not {proposal.operation}",
            )
        if (
            grapple_ops.live(proposal, character.index)
            or proposal.operation in grapple_ops.OPERATIONS
        ):
            grapple_ops.prepare(proposal, character, subjects or {})
            return
        if proposal.operation == Operation.WEAPON_ATTACK.value:
            attacks.prepare(proposal, character, subjects or {}, coordination)
            return
        if proposal.operation in _EDGES:
            subject = _edge_subject(proposal, character, subjects or {})
            # The preflight view carries every condition earlier operations
            # could apply: an Unconscious subject may be dying by the time its
            # turn begins, so its death save is checked now, unless its
            # Regeneration settles 0 Hit Points instead (checked here).
            unconscious = any(
                c.condition is ConditionKind.UNCONSCIOUS
                for c in subject.stored.state.conditions or ()
            )
            if proposal.operation == Operation.BEGIN_TURN.value:
                _refuse_turn_start_features(subject)
                hidden = proposal.visibility is RollVisibility.HIDDEN
                champion.preflight(subject, coordination, hidden)
                prose_holds.refuse_turn_start(
                    subject, (character, *(subjects or {}).values())
                )
                # Its Regeneration may regrow Loathsome Limbs: certified now.
                troll_limbs.authorities(subject)
                settled = damage.settles_at_turn_start(subject)
                if (lifecycle.dying(subject) or unconscious) and not settled:
                    lifecycle.prepare(subject)
            else:
                # Loathsome Limbs at any turn's end: what it reads refuses now
                # (the Turn's own hits are added by the service's preflight).
                active = coordination.active if coordination is not None else None
                troll_limbs.check_end(
                    (subjects or {}).values(), active.instance if active else 0
                )
            # #231 M2 martial: a repeated save's attested time, before any die.
            riders.check_repeat_saves(
                subject,
                riders.attested(proposal),
                "begin" if proposal.operation == Operation.BEGIN_TURN.value else "end",
            )
            return
        if proposal.operation in _ENCOUNTER:
            self._prepare_encounter(proposal, character, subjects or {})
            return
        if proposal.operation == Operation.DECLINE_REACTION.value:
            _decline_subject(proposal, character, subjects or {})
            return
        if proposal.operation == Operation.CREATURE_MOVE.value:
            _move_subject(proposal, subjects or {}, character)
            return
        if proposal.operation == Operation.READY.value:
            _ready_selection(proposal, character, subjects or {})
            return
        if proposal.operation == Operation.CLOSE_DOOR.value:
            _door_selection(proposal, character, subjects)
            return
        if proposal.operation == Operation.RAGE.value:
            rage.prepare(proposal, character)
            return
        if proposal.operation == Operation.REST.value:
            rest.prepare(proposal, character, subjects or {})
            return
        if proposal.operation in _RECOVERY:
            recovery.prepare(proposal, character, subjects or {})
            return
        if proposal.operation == Operation.ACTION_SURGE.value:
            martial.take_surge(proposal, character)  # pure: refuses before effects
            return
        if proposal.operation == Operation.SPECIES_TRAIT.value:  # #231 M2
            species_traits.prepare(proposal, character, subjects or {})
            return
        if proposal.operation == Operation.BREATH_WEAPON.value:  # #231 M2
            species_traits.prepare_breath(proposal, character, subjects or {})
            return
        if proposal.operation == Operation.CHANNEL_DIVINITY.value:  # #231 M2
            channel_divinity.prepare(proposal, character, subjects or {})
            return
        if proposal.operation == Operation.HELP.value:  # #231 M2 everyday
            everyday.take_help(proposal, character, subjects or {}, coordination)
            return
        if proposal.operation == Operation.DODGE.value:  # #231 M2 everyday
            dodge.take(proposal, character, coordination)
            return
        if proposal.operation == Operation.HIDE.value:  # #231 M2 everyday
            hide.prepare(proposal, character, subjects or {})
            if proposal.hide is not None and proposal.hide.hider is None:
                checks.prepare(proposal, character)
            return
        if proposal.operation == Operation.SEARCH.value and proposal.find:
            hide.prepare_find(proposal, character, subjects or {})
            return
        if proposal.operation == Operation.DON_DOFF.value:  # #231 M2 gear
            don_doff.take(proposal, character, coordination)
            return
        if proposal.operation == Operation.ITEM_GRANT.value:  # #231 M2 gear
            item_grant.take(proposal, character, subjects or {})
            return
        if proposal.operation == Operation.PURCHASE.value:  # #231 M2 gear
            purchase.take(proposal, character, subjects or {})
            return
        if proposal.operation == Operation.LIGHT_SOURCE.value:  # #231 M2 gear
            light.take(proposal, character)
            return
        if proposal.operation == Operation.BURNING.value:  # #231 M2 gear
            burning.take(proposal, character, subjects or {})
            return
        if proposal.operation == Operation.GEAR_USE.value:  # #231 M2 gear
            gear_use.take(proposal, character, subjects or {})
            return
        if proposal.operation == Operation.HAZARD.value:  # #231 M2 gear
            hazards.prepare(proposal, character, subjects or {}, coordination)
            return
        if proposal.operation == Operation.THROWN_ITEM.value:  # #231 M2 gear
            if proposal.net_escape is not None:
                thrown.prepare_escape(proposal, character, subjects or {})
            else:
                thrown.prepare(proposal, character, subjects or {})
            return
        if proposal.operation == Operation.CREATURE_ATTACK.value:
            with species_traits.hit_route(proposal):  # #231 M2 Stone's Endurance
                creature_attacks.prepare(
                    proposal, character, subjects or {}, coordination
                )
            return
        if proposal.operation == Operation.CREATURE_SAVE_EFFECT.value:
            creature_effects.prepare(proposal, character, subjects or {}, coordination)
            return
        if proposal.operation == Operation.CREATURE_SPECIES.value:
            creature_types.prepare_species(proposal, subjects or {})
            return
        if proposal.operation == Operation.CONTEST.value:
            contests.prepare(proposal, character, subjects or {})
            return
        if proposal.operation == Operation.STABILIZE.value:
            lifecycle.prepare_first_aid(proposal, character, subjects or {})
            return
        if proposal.operation in _ATTESTATIONS:
            lifecycle.attest(proposal, character, subjects or {})
            return
        if proposal.operation == Operation.DEATH_SAVING_THROW.value:
            raise AdjudicationRefusal(
                RefusalKind.INVALID_SELECTION,
                "a death save is made when a dying subject's turn begins "
                "(begin_turn), never named alone",
            )
        checks.prepare(proposal, character)

    def preview_effects(
        self,
        proposal: RollProposal,
        character: TurnCharacter,
        subjects: dict[tuple[str, str], TurnSubject],
        coordination: TurnCoordination | None,
    ) -> tuple[SheetEffect, ...]:
        """The certain effects of an operation the preflight just checked,
        for checking the turn's later operations against them: a Rage
        entered this Turn stands for a check after it, and an actor-turn edge
        ends what it expires, whatever its death save or recharge rolls.
        *coordination* is the turn document as the operation will read it."""
        hidden = proposal.visibility is RollVisibility.HIDDEN
        move = proposal.creature_move
        if move is not None and move.focus_step and coordination is not None:
            # #231 M2 party lane: a companion's paid Step of the Wind writes
            # its Focus Point with the move (a Disengaged leg never lapses to
            # an Opportunity Attack), so a later Focus spend sees it.
            from afterworlds.pipeline.rpg import economy

            stepper = SubjectReference(
                kind="character", subject_id=character.subject_id
            )
            if economy.STEPPED in economy._used(coordination, stepper):
                return ()
            return (economy.step_for_focus(character),)
        if proposal.operation in _EDGES:
            expired = _expired(proposal, character, subjects, coordination)
            if proposal.operation != Operation.BEGIN_TURN.value:
                # An attested timed end is certain; a repeated save is not.
                ended = _edge_subject(proposal, character, subjects)
                return (*expired, *riders.expiring(ended, riders.attested(proposal)))
            # Heroic Rally's regain is certain; Heroic Warrior's is a decision,
            # certain only on a hidden edge, where the standing preference
            # decides.
            subject = _edge_subject(proposal, character, subjects)
            return (*expired, *champion.certain(subject, coordination, hidden))
        if proposal.operation == Operation.REST.value:
            return rest.resolve(rest.prepare(proposal, character, subjects))[0]
        # Initiative is certain whatever its dice: a rest step later in the
        # Turn is checked against the rest it stops.
        if proposal.operation in _ENTRY:
            prepared = encounters.prepare_start(proposal, character, subjects)
            rollers = tuple(r for g in prepared.groups for r in g.members)
            return _initiative_stops(rollers, character, subjects, hidden)
        if proposal.operation == Operation.INITIATIVE.value:
            me = SubjectRef(kind="character", subject_id=character.subject_id)
            return _initiative_stops((me,), character, subjects, hidden)
        if proposal.operation == Operation.SPECIES_TRAIT.value:
            # A trait started this Turn stands for a check after it.
            return species_traits.take(
                species_traits.prepare(proposal, character, subjects), coordination
            )[0]
        if proposal.operation == Operation.DODGE.value:
            # A Dodge taken this Turn stands for an attack checked after it.
            return dodge.take(proposal, character, coordination)[0]
        if proposal.operation == Operation.CHANNEL_DIVINITY.value:
            # A Divine Sense begun this Turn stands for a step after it.
            return channel_divinity.take(
                channel_divinity.prepare(proposal, character, subjects)
            )[0]
        if proposal.operation == Operation.WEAPON_ATTACK.value and not (
            grapple_ops.live(proposal, character.index)
        ):
            # An attack roll (not a routed Grapple's or Shove's save) ends
            # hiding whatever its dice: a later attack this Turn is unhidden.
            # A Sacred Weapon it begins stands for the Turn's later attacks.
            return (
                *hide.end(character),
                *channel_divinity.preview_imbue(proposal, character),
            )
        if (
            proposal.operation == Operation.CREATURE_ATTACK.value
            and proposal.creature_attack is not None
        ):
            # Likewise a hidden creature's attack roll ends its hiding.
            by = proposal.creature_attack.attacker
            attacker = subjects.get((by.kind, str(by.subject_id)))
            return hide.end(attacker) if attacker is not None else ()
        if proposal.operation != Operation.RAGE.value:
            return ()
        effects, _ = rage.resolve(
            rage.prepare(proposal, character), coordination, instance_id="preflight"
        )
        return effects

    def possible_conditions(
        self,
        proposal: RollProposal,
        _character: TurnCharacter,
        subjects: dict[tuple[str, str], TurnSubject],
    ) -> dict[tuple[str, str], frozenset[ConditionKind]]:
        """Every condition *proposal* could apply, by subject, whatever its
        dice give: the preflight checks the turn's later operations with
        them present. Checks change no state."""
        if grapple_ops.live(proposal, _character.index):
            return grapple_ops.possible_conditions(proposal)
        if proposal.operation == Operation.WEAPON_ATTACK.value:
            return attacks.possible_conditions(proposal, subjects)
        if proposal.operation == Operation.CREATURE_ATTACK.value:
            return creature_attacks.possible_conditions(proposal, _character, subjects)
        if proposal.operation == Operation.CREATURE_SAVE_EFFECT.value:
            return creature_effects.possible_conditions(proposal, _character, subjects)
        if proposal.operation in (
            Operation.STABILIZE.value,
            *_ATTESTATIONS,
            *_RECOVERY,
        ):
            # Ending a knockout's or a regained creature's Unconscious leaves
            # it Prone (a recovery operation's target; its user is never at 0).
            ref = proposal.subject
            if ref is not None:
                return {
                    (ref.kind, str(ref.subject_id)): frozenset({ConditionKind.PRONE})
                }
        if proposal.operation == Operation.BEGIN_TURN.value:
            subject = _edge_subject(proposal, _character, subjects)
            if lifecycle.dying(subject) or damage.may_wake_at_turn_start(subject):
                # A natural 20, or Regeneration at 0, ends Unconscious and
                # leaves the subject Prone.
                return {attacks.subject_key(subject): frozenset({ConditionKind.PRONE})}
        return {}

    def not_triggered(
        self, proposal: RollProposal, gm_cheating: bool, what: str = "cleave"
    ) -> ResolvedAdjudicationRecord:
        """An extra attack when the attack before it did not hit (Cleave's,
        or a creature entry's follow-up): no die, no effect, and Cleave's
        once-per-turn use is not taken."""
        return ResolvedAdjudicationRecord(
            check_label=proposal.check_label,
            visibility=proposal.visibility,
            expression="",
            raw_rolls=(),
            modifiers_json=json.dumps(
                {"operation": proposal.operation, what: "not_triggered"}
            ),
            total=0,
            outcome="undetermined",
            sheet_effects=(),
            source=("hidden" if proposal.visibility is RollVisibility.HIDDEN else "ai"),
            gm_cheating_at_roll=gm_cheating,
        )

    def move_record(
        self,
        proposal: RollProposal,
        subjects: dict[tuple[str, str], TurnSubject],
        move: CreatureMoveRef,
        gm_cheating: bool,
        *,
        seen: bool,
    ) -> ResolvedAdjudicationRecord:
        """The record of a ``creature_move`` the service planned on the map
        (issue #211 M2b3c1): no die, the route and the certificate. A move
        the party sees at neither end is hidden."""
        creature = _move_subject(proposal, subjects)
        assert creature.index is not None
        certificate = certify(Operation.CREATURE_MOVE, creature.index)
        visibility = RollVisibility.SHOWN if seen else RollVisibility.HIDDEN
        return ResolvedAdjudicationRecord(
            check_label=proposal.check_label,
            visibility=visibility,
            expression="",
            raw_rolls=(),
            modifiers_json=json.dumps(
                {
                    "operation": proposal.operation,
                    "certificate": certificate.as_json(),
                    "token": move.token_id,
                    "travelled": list(move.travelled),
                    "movement_spent_ft": move.movement_spent_ft,
                    "dash": move.dash,
                    "disengage": move.disengage,
                    "stopped_by": move.stopped_by,
                    "aware_of": list(move.aware_of),
                },
                sort_keys=True,
            ),
            total=0,
            outcome="undetermined",
            sheet_effects=(),
            source="ai" if seen else "hidden",
            gm_cheating_at_roll=gm_cheating,
            creature_move=move,
        )

    def lifecycle_changes(self, proposal: RollProposal) -> set[tuple[str, str]]:
        """Subjects whose hit points, death state or recovery instances
        *proposal* could change, whatever its dice give."""
        sel = proposal.weapon_attack or proposal.creature_attack
        if sel is not None:
            return {(sel.target.kind, str(sel.target.subject_id))}
        if proposal.creature_save_effect is not None:
            return {
                (r.kind, str(r.subject_id))
                for r in proposal.creature_save_effect.targets
            }
        if (
            proposal.operation in (*_EDGES, *_LIFECYCLE, *_RECOVERY)
            and proposal.subject
        ):
            # A recovery operation's target regains Hit Points (#231 M2 D4).
            ref = proposal.subject
            return {(ref.kind, str(ref.subject_id))}
        return set()

    def plain_opening(
        self,
        proposal: RollProposal,
        character: TurnCharacter,
        subjects: dict[tuple[str, str], TurnSubject],
    ) -> set[tuple[str, str]]:
        """The subject whose turn *proposal* opens without a death save: a
        ``begin_turn`` for a subject neither dying nor Unconscious (issue
        #211 M2b3c1). Its hit points, death state and conditions stay as the
        Turn read them, so a move priced on that reading still holds.
        Effects the edge ends only lift a hold, and a recharge doesn't touch
        movement; nor do Heroic Rally's Hit Points or Heroic Warrior's
        Heroic Inspiration (C24)."""
        if proposal.operation != Operation.BEGIN_TURN.value:
            return set()
        try:
            # Refusals are the edge's own preflight's to raise, in order;
            # here an unreadable subject is simply not a plain opening.
            subject = _edge_subject(proposal, character, subjects)
            if lifecycle.dying(subject):
                return set()
        except AdjudicationRefusal:
            return set()
        if any(
            c.condition is ConditionKind.UNCONSCIOUS
            for c in subject.stored.state.conditions or ()
        ):
            return set()
        return {attacks.subject_key(subject)}

    def lifecycle_reads(self, proposal: RollProposal) -> set[tuple[str, str]]:
        """Subjects whose dying, knocked-out or recovery-instance state
        *proposal*'s validity turns on."""
        if proposal.operation in _LIFECYCLE and proposal.subject is not None:
            ref = proposal.subject
            return {(ref.kind, str(ref.subject_id))}
        return set()

    def relentless_targets(
        self,
        proposal: RollProposal,
        character: TurnCharacter,
        subjects: dict[tuple[str, str], TurnSubject],
    ) -> set[tuple[str, str]]:
        """The Orcs above 0 Hit Points *proposal*'s damage can reach whose
        preflight judged the drop on Hit Points an earlier operation of the
        Turn may already have lowered (#231 M1): untyped, or typed with a use
        left on a route that cannot ask (:func:`.orc.judged_on_hit_points`).
        A creature's damage to the acting character offers it, whatever the
        Hit Points, and to a classed companion the GameMaster's (#231 M2,
        :func:`.orc.gm_asks`, as the damage preflight reads it)."""
        sel = proposal.weapon_attack or proposal.creature_attack
        effect = proposal.creature_save_effect
        refs = [sel.target] if sel is not None else []
        refs += list(effect.targets) if effect is not None else []
        me = attacks.subject_key(character)
        found: set[tuple[str, str]] = set()
        for ref in refs:
            key = (ref.kind, str(ref.subject_id))
            subject = character if key == me else subjects.get(key)
            if subject is None:
                continue
            offered = proposal.weapon_attack is None and (
                key == me or orc.gm_asks(subject)
            )
            if orc.judged_on_hit_points(subject, offered):
                found.add(key)
        return found

    def prose_held_targets(
        self,
        proposal: RollProposal,
        character: TurnCharacter,
        subjects: dict[tuple[str, str], TurnSubject],
    ) -> set[tuple[str, str]]:
        """Subjects whose held prose trait *proposal*'s preflight judged on
        the Turn's state (#231 M1, WS-D): a damage target whose hold turns
        on its Hit Points (:func:`.prose_holds.state_held`), and a
        ``begin_turn`` subject with Berserk or Barbed Hide."""
        refs = list(self.prose_touched(proposal))
        if proposal.creature_attack is not None:
            refs.remove(self._key(proposal.creature_attack.attacker))
        turn = proposal.operation == Operation.BEGIN_TURN.value
        if turn and proposal.subject is not None:
            refs.append(self._key(proposal.subject))
        # #231 M1 AC2: a death read from a maximum an open increase may raise,
        # judged on the Turn's Hit Points: held only where this damages it.
        damaged = {self._key(r) for r in self._damage_targets(proposal)}
        found: set[tuple[str, str]] = set()
        for key in refs:
            subject = (
                character
                if key == attacks.subject_key(character)
                else subjects.get(key)
            )
            if subject is not None and (
                prose_holds.state_held(subject, turn)
                or (key in damaged and open_maximum.holds(subject))
            ):
                found.add(key)
        return found

    @staticmethod
    def _damage_targets(proposal: RollProposal) -> list[SubjectRef]:
        """The subjects *proposal*'s damage is dealt to: an attack's target,
        a save effect's targets (not a contest's parties or an attacker)."""
        sel = proposal.weapon_attack or proposal.creature_attack
        effect = proposal.creature_save_effect
        return [
            *([sel.target] if sel is not None else []),
            *(effect.targets if effect is not None else ()),
        ]

    @staticmethod
    def _key(ref: SubjectRef) -> tuple[str, str]:
        return ref.kind, str(ref.subject_id)

    def prose_touched(self, proposal: RollProposal) -> set[tuple[str, str]]:
        """Subjects *proposal* can damage or grapple: an attack's target and
        attacker, a save effect's targets, a contest's parties."""
        weapon, creature = proposal.weapon_attack, proposal.creature_attack
        effect, contest = proposal.creature_save_effect, proposal.contest
        refs = [weapon.target] if weapon is not None else []
        if creature is not None:
            refs += [creature.target, creature.attacker]
        refs += list(effect.targets) if effect is not None else []
        if contest is not None:
            refs += [contest.initiator.subject, contest.resister.subject]
        return {self._key(r) for r in refs if r is not None}

    def savers(
        self,
        proposal: RollProposal,
        character: TurnCharacter,
        subjects: dict[tuple[str, str], TurnSubject],
    ) -> list[tuple[str, str]]:
        """The subjects *proposal* could force to save: Topple's target, a
        creature hit effect's save target, a save effect's targets, and each
        creature a Deflect Attacks redirect names (#231 M2)."""
        forced = self._forced_savers(proposal, character, subjects)
        stated = proposal.hit_defense
        named = [
            (r.kind, str(r.subject_id))
            for r in (stated.redirect_within if stated is not None else ())
        ]
        return forced + [k for k in dict.fromkeys(named) if k not in forced]

    def _forced_savers(
        self,
        proposal: RollProposal,
        character: TurnCharacter,
        subjects: dict[tuple[str, str], TurnSubject],
    ) -> list[tuple[str, str]]:
        area = proposal.creature_save_effect
        if area is not None:
            return [(r.kind, str(r.subject_id)) for r in area.targets]
        attack = proposal.creature_attack
        if attack is not None:
            creature = subjects.get(
                (attack.attacker.kind, str(attack.attacker.subject_id))
            )
            if isinstance(creature, TurnCreature):
                try:
                    rider = creature_attacks._attack_fact(
                        creature, attack.entry
                    ).hit_effect
                except AdjudicationRefusal:
                    return []
                if rider is not None and rider.rider_save is not None:
                    return [(attack.target.kind, str(attack.target.subject_id))]
            return []
        weapon = proposal.weapon_attack
        if weapon is not None and weapon.mastery and attacks.topples(character, weapon):
            return [(weapon.target.kind, str(weapon.target.subject_id))]
        return []

    def may_ask_after_dice(
        self, proposal: RollProposal, character: TurnCharacter
    ) -> bool:
        """Whether *proposal* could stop for the Sojourner's own decision
        after its dice, whatever the dice handling: a creature's damage to
        the acting character, raging with Relentless Rage (CRD Issue 15d), or
        an Orc with Relentless Endurance's use left on a shown drop (#231 M1;
        a hidden drop follows the standing preference)."""
        if proposal.creature_save_effect is not None:
            refs = list(proposal.creature_save_effect.targets)
        elif proposal.creature_attack is not None:
            refs = [proposal.creature_attack.target]
        else:
            return False
        me = ("character", str(character.subject_id))
        hidden = proposal.visibility is RollVisibility.HIDDEN
        return me in {(r.kind, str(r.subject_id)) for r in refs} and (
            rage.relentless_holder(character) or orc.asks(character, hidden)
        )

    def sunlight_rollers(
        self,
        proposal: RollProposal,
        character: TurnCharacter,
        subjects: dict[tuple[str, str], TurnSubject],
    ) -> tuple[set[tuple[str, str]], list[SubjectRef]]:
        """The subjects that could make a saving throw or a contest check in
        *proposal*, and those of them, in order, whose roll turns on sunlight
        (CRD Issue 15d): each needs its exposure determined for this roll."""
        from afterworlds.ingestion.mechanical.representation import RollContext
        from afterworlds.pipeline.rpg.defense import turns_on_sunlight

        test = RollContext.D20_TEST
        rolling = [
            (key, (RollContext.SAVING_THROW, test))
            for key in self.savers(proposal, character, subjects)
        ]
        if proposal.contest is not None:
            rolling += [
                ((ref.kind, str(ref.subject_id)), (RollContext.ABILITY_CHECK, test))
                for ref in (
                    proposal.contest.initiator.subject,
                    proposal.contest.resister.subject,
                )
            ]
        needing: dict[tuple[str, str], SubjectRef] = {}
        for key, contexts in rolling:
            if turns_on_sunlight(subjects.get(key), contexts):
                needing[key] = SubjectRef.model_validate(
                    {"kind": key[0], "subject_id": key[1]}
                )
        return {key for key, _ in rolling}, list(needing.values())

    def moved_subjects(self, proposal: RollProposal) -> set[tuple[str, str]]:
        """Subjects *proposal* could move (Push)."""
        if proposal.operation == Operation.WEAPON_ATTACK.value:
            return attacks.moved_subjects(proposal)
        return set()

    def spatial_subjects(
        self, proposal: RollProposal, character: TurnCharacter
    ) -> set[tuple[str, str]]:
        """Subjects *proposal*'s spatial facts are about."""
        if proposal.operation == Operation.WEAPON_ATTACK.value:
            return attacks.spatial_subjects(proposal, character)
        sel = proposal.creature_attack
        if sel is not None:
            named = (
                *(sel.hostiles_within_5_feet or ()),
                *(sel.allies_within_5_feet_of_target or ()),
                *(sel.auras_in_range or ()),
            )
            return {
                (sel.attacker.kind, str(sel.attacker.subject_id)),
                (sel.target.kind, str(sel.target.subject_id)),
                *((r.kind, str(r.subject_id)) for r in named),
            }
        area = proposal.creature_save_effect
        if area is not None:
            return {(area.source.kind, str(area.source.subject_id))} | {
                (r.kind, str(r.subject_id))
                for r in (
                    *area.targets,
                    *(area.auras_in_range or ()),
                    *(c.holder for c in area.aura_coverage or ()),
                    *(area.enemies_in_area or ()),
                )
            }
        return set()

    def resolve_roll(
        self,
        proposal: RollProposal,
        character: TurnCharacter,
        rule_slice: ActiveRuleSlice | None,
        dice_service: DiceService,
        gm_cheating: bool,
        subjects: dict[tuple[str, str], TurnSubject] | None = None,
        coordination: TurnCoordination | None = None,
    ) -> ResolvedAdjudicationRecord:
        """Resolve a backend (shown or hidden) roll into an immutable record.

        The record carries the code-derived DC, outcome and full provenance
        (operation, identity, modifier breakdown, Advantage sources and the
        certificate). ``rule_slice`` is unused: authority is the character's
        exact binding. A ``PLAYER`` proposal resolves like a shown one: who
        rolls each die is the dice source's concern (CRD Issue 15b).
        """
        source: Literal["hidden", "ai"] = (
            "hidden" if proposal.visibility is RollVisibility.HIDDEN else "ai"
        )
        if proposal.operation in _EDGES:
            return self._resolve_edge(
                proposal,
                character,
                dice_service,
                gm_cheating,
                subjects or {},
                coordination,
            )
        if proposal.operation in _ENCOUNTER:
            return self._resolve_encounter(
                proposal,
                character,
                dice_service,
                gm_cheating,
                subjects or {},
                coordination,
            )
        if proposal.operation == Operation.READY.value:
            _ready_selection(proposal, character, subjects or {})
            assert character.index is not None and proposal.ready is not None
            certificate = certify(Operation.READY, character.index)
            return ResolvedAdjudicationRecord(
                check_label=proposal.check_label,
                visibility=proposal.visibility,
                expression="",
                raw_rolls=(),
                modifiers_json=json.dumps(
                    {
                        "operation": proposal.operation,
                        "certificate": certificate.as_json(),
                        "ready": proposal.ready.model_dump(mode="json"),
                    },
                    sort_keys=True,
                ),
                total=0,
                outcome="undetermined",
                sheet_effects=(),
                source=source,
                gm_cheating_at_roll=gm_cheating,
                readied=proposal.ready,
            )
        if proposal.operation == Operation.CLOSE_DOOR.value:
            shutter = _door_selection(proposal, character, subjects)
            assert character.index is not None
            holder = (
                SubjectReference(kind="character", subject_id=character.subject_id)
                if shutter is None
                else SubjectReference(kind="creature", subject_id=shutter.subject_id)
            )
            held = (
                None
                if coordination is None or coordination.encounter is None
                else coordination.encounter.readied_by(holder)
            )
            if held is None or held.response.door_id is None:
                raise AdjudicationRefusal(
                    RefusalKind.INVALID_SELECTION,
                    "close_door shuts the door of a Ready its holder holds",
                )
            certificate = certify(Operation.CLOSE_DOOR, character.index)
            return ResolvedAdjudicationRecord(
                check_label=proposal.check_label,
                visibility=proposal.visibility,
                expression="",
                raw_rolls=(),
                modifiers_json=json.dumps(
                    {
                        "operation": proposal.operation,
                        "certificate": certificate.as_json(),
                        "reaction_to": proposal.reaction_to,
                        "door": held.response.door_id,
                    },
                    sort_keys=True,
                ),
                total=0,
                outcome="undetermined",
                sheet_effects=(),
                source=source,
                gm_cheating_at_roll=gm_cheating,
                door_closed=held.response.door_id,
                reaction=(
                    None
                    if shutter is None
                    else ReactionRef(
                        trigger_id=proposal.reaction_to or "",
                        reactor=shutter,
                        taken=True,
                    )
                ),
            )
        if proposal.operation in (
            Operation.HELP.value,
            Operation.DODGE.value,
            Operation.DON_DOFF.value,
            Operation.ITEM_GRANT.value,
            Operation.PURCHASE.value,
            Operation.LIGHT_SOURCE.value,
        ):
            # #231 M2 everyday and gear: no die.
            helped, provenance = (
                everyday.take_help(proposal, character, subjects or {}, coordination)
                if proposal.operation == Operation.HELP.value
                else (
                    dodge.take(proposal, character, coordination)
                    if proposal.operation == Operation.DODGE.value
                    else (
                        don_doff.take(proposal, character, coordination)
                        if proposal.operation == Operation.DON_DOFF.value
                        else (
                            purchase.take(proposal, character, subjects or {})
                            if proposal.operation == Operation.PURCHASE.value
                            else (
                                light.take(proposal, character)
                                if proposal.operation == Operation.LIGHT_SOURCE.value
                                else item_grant.take(
                                    proposal, character, subjects or {}
                                )
                            )
                        )
                    )
                )
            )
            return ResolvedAdjudicationRecord(
                check_label=proposal.check_label,
                visibility=proposal.visibility,
                expression="",
                raw_rolls=(),
                modifiers_json=provenance,
                total=0,
                outcome="undetermined",
                sheet_effects=helped,
                source=source,
                gm_cheating_at_roll=gm_cheating,
            )
        if proposal.operation in (
            Operation.BURNING.value,
            Operation.GEAR_USE.value,
        ):  # #231 M2 gear: no die
            effects, provenance = (
                burning.take(proposal, character, subjects or {})
                if proposal.operation == Operation.BURNING.value
                else gear_use.take(proposal, character, subjects or {})
            )
            return ResolvedAdjudicationRecord(
                check_label=proposal.check_label,
                visibility=proposal.visibility,
                expression="",
                raw_rolls=(),
                modifiers_json=provenance,
                total=0,
                outcome="undetermined",
                sheet_effects=effects,
                source=source,
                gm_cheating_at_roll=gm_cheating,
            )
        if proposal.operation == Operation.HAZARD.value:  # #231 M2 gear
            effects, provenance = hazards.resolve(
                hazards.prepare(proposal, character, subjects or {}, coordination),
                dice_service,
            )
            return ResolvedAdjudicationRecord(
                check_label=proposal.check_label,
                visibility=proposal.visibility,
                expression="",
                raw_rolls=(),
                modifiers_json=provenance,
                total=0,
                outcome="undetermined",
                sheet_effects=effects,
                source=source,
                gm_cheating_at_roll=gm_cheating,
            )
        if (
            proposal.operation == Operation.THROWN_ITEM.value
            and proposal.net_escape is not None
        ):  # #231 M2 gear: freeing a creature from a Net
            effects, provenance, drawn, total = thrown.escape(
                thrown.prepare_escape(proposal, character, subjects or {}),
                dice_service,
            )
            return ResolvedAdjudicationRecord(
                check_label=proposal.check_label,
                visibility=proposal.visibility,
                expression=drawn.expression,
                raw_rolls=tuple(drawn.raw_rolls),
                modifiers_json=provenance,
                total=total,
                outcome=(
                    "success"
                    if json.loads(provenance)["net_escape"]["result"] == "freed"
                    else "failure"
                ),
                sheet_effects=effects,
                source=source,
                gm_cheating_at_roll=gm_cheating,
            )
        if proposal.operation == Operation.THROWN_ITEM.value:  # #231 M2 gear
            effects, provenance = thrown.throw(
                thrown.prepare(proposal, character, subjects or {}), dice_service
            )
            return ResolvedAdjudicationRecord(
                check_label=proposal.check_label,
                visibility=proposal.visibility,
                expression="",
                raw_rolls=(),
                modifiers_json=provenance,
                total=0,
                outcome="undetermined",
                sheet_effects=effects,
                source=source,
                gm_cheating_at_roll=gm_cheating,
            )
        if proposal.operation in (
            Operation.SPECIES_TRAIT.value,
            Operation.BREATH_WEAPON.value,
            Operation.CHANNEL_DIVINITY.value,
        ):
            effects, provenance = (
                channel_divinity.take(
                    channel_divinity.prepare(proposal, character, subjects or {})
                )
                if proposal.operation == Operation.CHANNEL_DIVINITY.value
                else (
                    species_traits.take(
                        species_traits.prepare(proposal, character, subjects or {}),
                        coordination,
                        dice_service,
                    )
                    if proposal.operation == Operation.SPECIES_TRAIT.value
                    else species_traits.breathe(
                        species_traits.prepare_breath(
                            proposal, character, subjects or {}
                        ),
                        dice_service,
                    )
                )
            )
            return ResolvedAdjudicationRecord(
                check_label=proposal.check_label,
                visibility=proposal.visibility,
                expression="",
                raw_rolls=(),
                modifiers_json=provenance,
                total=0,
                outcome="undetermined",
                sheet_effects=effects,
                source=source,
                gm_cheating_at_roll=gm_cheating,
            )
        if proposal.operation == Operation.ACTION_SURGE.value:
            surged, provenance = martial.take_surge(proposal, character)
            return ResolvedAdjudicationRecord(
                check_label=proposal.check_label,
                visibility=proposal.visibility,
                expression="",
                raw_rolls=(),
                modifiers_json=provenance,
                total=0,
                outcome="undetermined",
                sheet_effects=surged,
                source=source,
                gm_cheating_at_roll=gm_cheating,
            )
        if proposal.operation in _RECOVERY:
            # Each die is its own described roll (its own step and audit row,
            # as first aid's recovery die); the faces ride in the provenance.
            effects, provenance, _ = recovery.resolve(
                proposal, character, subjects or {}, dice_service
            )
            return ResolvedAdjudicationRecord(
                check_label=proposal.check_label,
                visibility=proposal.visibility,
                expression="",
                raw_rolls=(),
                modifiers_json=provenance,
                total=0,
                outcome="undetermined",
                sheet_effects=effects,
                source=source,
                gm_cheating_at_roll=gm_cheating,
            )
        if proposal.operation in (Operation.RAGE.value, Operation.REST.value):
            effects, provenance = (
                rage.resolve(
                    rage.prepare(proposal, character), coordination, dice=dice_service
                )
                if proposal.operation == Operation.RAGE.value
                else rest.resolve(
                    rest.prepare(proposal, character, subjects or {}), dice_service
                )
            )
            return ResolvedAdjudicationRecord(
                check_label=proposal.check_label,
                visibility=proposal.visibility,
                expression="",
                raw_rolls=(),
                modifiers_json=provenance,
                total=0,
                outcome="undetermined",
                sheet_effects=effects,
                source=source,
                gm_cheating_at_roll=gm_cheating,
            )
        if proposal.operation == Operation.DECLINE_REACTION.value:
            reactor = _decline_subject(proposal, character, subjects or {})
            assert proposal.reaction_to is not None
            return ResolvedAdjudicationRecord(
                check_label=proposal.check_label,
                visibility=proposal.visibility,
                expression="",
                raw_rolls=(),
                modifiers_json=json.dumps(
                    {
                        "operation": proposal.operation,
                        "reaction_to": proposal.reaction_to,
                        "subject": reactor.model_dump(mode="json"),
                    },
                    sort_keys=True,
                ),
                total=0,
                outcome="undetermined",
                sheet_effects=(),
                source=source,
                gm_cheating_at_roll=gm_cheating,
                reaction=ReactionRef(
                    trigger_id=proposal.reaction_to, reactor=reactor, taken=False
                ),
            )
        if proposal.operation == Operation.CREATURE_ATTACK.value:
            with species_traits.hit_route(proposal):  # #231 M2 Stone's Endurance
                struck = creature_attacks.roll(
                    creature_attacks.prepare(
                        proposal, character, subjects or {}, coordination
                    ),
                    dice_service,
                    coordination,
                )
            return ResolvedAdjudicationRecord(
                check_label=proposal.check_label,
                visibility=proposal.visibility,
                expression=struck.prepared.expression,
                raw_rolls=struck.raw_rolls,
                modifiers_json=struck.provenance_json(),
                total=struck.total,
                dc=struck.prepared.target_ac,
                outcome=(
                    "critical_success"
                    if struck.critical
                    else "success" if struck.hit else "failure"
                ),
                # #231 M2 everyday: a hidden attacker's hiding ends after it.
                sheet_effects=(
                    *struck.effects,
                    *hide.end(struck.prepared.attacker),
                ),
                source=source,
                gm_cheating_at_roll=gm_cheating,
                reaction=(
                    ReactionRef(
                        trigger_id=proposal.reaction_to,
                        reactor=struck.prepared.selection.attacker,
                        taken=True,
                    )
                    if proposal.reaction_to is not None
                    else None
                ),
                # #231 M2: the target's defensive Reaction, where taken.
                reactions_taken=struck.reactions_taken,
            )
        if proposal.operation == Operation.CONTEST.value:
            return contests.roll(
                contests.prepare(proposal, character, subjects or {}),
                dice_service,
                proposal,
                gm_cheating,
            )
        if proposal.operation == Operation.CREATURE_SPECIES.value:
            recorded, provenance = creature_types.record_species(
                creature_types.prepare_species(proposal, subjects or {})
            )
            return ResolvedAdjudicationRecord(
                check_label=proposal.check_label,
                visibility=proposal.visibility,
                expression="",
                raw_rolls=(),
                modifiers_json=provenance,
                total=0,
                outcome="undetermined",
                sheet_effects=(recorded,),
                source=source,
                gm_cheating_at_roll=gm_cheating,
            )
        if proposal.operation == Operation.CREATURE_SAVE_EFFECT.value:
            effect = creature_effects.roll(
                creature_effects.prepare(
                    proposal, character, subjects or {}, coordination
                ),
                dice_service,
                coordination,
            )
            return ResolvedAdjudicationRecord(
                check_label=proposal.check_label,
                visibility=proposal.visibility,
                expression="",
                raw_rolls=(),
                modifiers_json=effect.provenance_json(),
                total=0,
                outcome="undetermined",
                sheet_effects=effect.effects,
                source=source,
                gm_cheating_at_roll=gm_cheating,
            )
        if proposal.operation == Operation.STABILIZE.value:
            aid = lifecycle.roll_first_aid(
                lifecycle.prepare_first_aid(proposal, character, subjects or {}),
                dice_service,
                character,
                hidden=proposal.visibility is RollVisibility.HIDDEN,
            )
            return ResolvedAdjudicationRecord(
                check_label=proposal.check_label,
                visibility=proposal.visibility,
                expression=aid.prepared.check.expression,
                raw_rolls=aid.rolled.raw_rolls,
                modifiers_json=aid.provenance_json(),
                total=aid.rolled.total,
                dc=aid.prepared.check.dc,
                outcome="success" if aid.rolled.outcome == "success" else "failure",
                sheet_effects=aid.effects,
                source=source,
                gm_cheating_at_roll=gm_cheating,
            )
        if proposal.operation in _ATTESTATIONS:
            attested = lifecycle.attest(proposal, character, subjects or {})
            return ResolvedAdjudicationRecord(
                check_label=proposal.check_label,
                visibility=proposal.visibility,
                expression="",
                raw_rolls=(),
                modifiers_json=attested.provenance_json(proposal),
                total=0,
                outcome="undetermined",
                sheet_effects=attested.effects,
                source=source,
                gm_cheating_at_roll=gm_cheating,
            )
        if (
            grapple_ops.live(proposal, character.index)
            or proposal.operation in grapple_ops.OPERATIONS
        ):
            routed = grapple_ops.resolve(
                proposal, character, subjects or {}, dice_service
            )
            grapple_outcomes: dict[str, _Outcome] = {
                "success": "success",
                "failure": "failure",
                "undetermined": "undetermined",
            }
            return ResolvedAdjudicationRecord(
                check_label=proposal.check_label,
                visibility=proposal.visibility,
                expression=routed.expression,
                raw_rolls=routed.raw_rolls,
                modifiers_json=routed.provenance_json,
                total=routed.total,
                dc=routed.dc,
                outcome=grapple_outcomes[routed.outcome],
                sheet_effects=routed.effects,
                source=source,
                gm_cheating_at_roll=gm_cheating,
            )
        if proposal.operation == Operation.WEAPON_ATTACK.value:
            attack = attacks.roll(
                attacks.prepare(proposal, character, subjects or {}, coordination),
                dice_service,
                character,
                coordination,
            )
            attack_outcomes: dict[str, _Outcome] = {
                "success": "success",
                "failure": "failure",
                "critical_success": "critical_success",
            }
            return ResolvedAdjudicationRecord(
                check_label=proposal.check_label,
                visibility=proposal.visibility,
                expression=attack.prepared.expression,
                raw_rolls=attack.raw_rolls,
                modifiers_json=attack.provenance_json(),
                total=attack.total,
                dc=attack.prepared.target_ac,
                outcome=attack_outcomes[attack.outcome],
                # #231 M2 everyday: hiding ends immediately after the roll.
                sheet_effects=(*attack.effects, *hide.end(character)),
                source=source,
                gm_cheating_at_roll=gm_cheating,
                # Uses the roll took after its die (Sneak Attack, #231 M2);
                # the service adds the ones it priced before any die.
                turn_uses=attack.turn_uses,
                # #231 M2: a character target's defensive Reaction, where taken.
                reactions_taken=attack.reactions_taken,
            )
        if proposal.operation == Operation.HIDE.value:  # #231 M2 everyday
            hide.prepare(proposal, character, subjects or {})
            if proposal.stop_hiding is not None:
                # The GameMaster's attested ending: no die.
                return ResolvedAdjudicationRecord(
                    check_label=proposal.check_label,
                    visibility=proposal.visibility,
                    expression="",
                    raw_rolls=(),
                    modifiers_json=json.dumps(
                        {"operation": "hide", "stop_hiding": proposal.stop_hiding},
                        sort_keys=True,
                    ),
                    # No die: the established no-die record (as an edge's).
                    total=0,
                    outcome="undetermined",
                    sheet_effects=hide.end(character),
                    source=source,
                    gm_cheating_at_roll=gm_cheating,
                )
            if proposal.hide is not None and proposal.hide.hider is not None:
                # A creature's hide: its printed check, always hidden.
                drawn, hid_total, hid_dc, hid_outcome, hid_effects, hid_by = (
                    hide.creature_hide(
                        proposal, character, subjects or {}, dice_service
                    )
                )
                return ResolvedAdjudicationRecord(
                    check_label=proposal.check_label,
                    visibility=proposal.visibility,
                    expression=drawn.expression,
                    raw_rolls=tuple(drawn.raw_rolls),
                    modifiers_json=json.dumps(hid_by, sort_keys=True),
                    total=hid_total,
                    dc=hid_dc,
                    outcome=hid_outcome,
                    sheet_effects=hid_effects,
                    source="hidden",
                    gm_cheating_at_roll=gm_cheating,
                )
        if proposal.operation == Operation.SEARCH.value and proposal.find:
            drawn, found_total, found_outcome, found_effects, found_by = hide.find(
                proposal, character, subjects or {}, dice_service
            )
            return ResolvedAdjudicationRecord(
                check_label=proposal.check_label,
                visibility=proposal.visibility,
                expression=drawn.expression,
                raw_rolls=tuple(drawn.raw_rolls),
                modifiers_json=json.dumps(found_by, sort_keys=True),
                total=found_total,
                dc=None,
                outcome=found_outcome,
                sheet_effects=found_effects,
                source=source,
                gm_cheating_at_roll=gm_cheating,
            )
        rolled = checks.roll(
            checks.prepare(proposal, character),
            dice_service,
            ("character", str(character.subject_id)),
            # A hidden check could not offer its ability choice unrevealed: the
            # player's standing preference decides it (#231 Owner ruling).
            offer=proposal.visibility is not RollVisibility.HIDDEN,
        )
        # #231 M2 Tactical Mind: a failed check may spend Second Wind.
        rolled, tactical_spent = tactical.after(
            rolled,
            character,
            dice_service,
            hidden=proposal.visibility is RollVisibility.HIDDEN,
        )
        outcomes: dict[str, _Outcome] = {
            "success": "success",
            "failure": "failure",
            # Initiative: a total with no comparison (#191 AC5).
            "undetermined": "undetermined",
        }
        outcome = outcomes[rolled.outcome]
        provenance = rolled.provenance_json()
        rolled_initiative: tuple[SheetEffect, ...] = ()
        if proposal.operation == Operation.INITIATIVE.value:
            hidden = proposal.visibility is RollVisibility.HIDDEN
            regained, provenance = _persistent_rage(
                character, dice_service, provenance, hidden
            )
            rolled_initiative = (
                *_initiative_stops(
                    (SubjectRef(kind="character", subject_id=character.subject_id),),
                    character,
                    subjects or {},
                    hidden,
                ),
                *regained,
            )

        return ResolvedAdjudicationRecord(
            check_label=proposal.check_label,
            visibility=proposal.visibility,
            expression=rolled.prepared.expression,
            raw_rolls=rolled.raw_rolls,
            modifiers_json=provenance,
            total=rolled.total,
            dc=rolled.prepared.dc,
            outcome=outcome,
            sheet_effects=(
                *rolled_initiative,
                *tactical_spent,
                *everyday.spend_check_help(
                    character.subject_id, rolled.prepared.help_used
                ),
                *(
                    hide.resolved(
                        character,
                        outcome,
                        rolled.total,
                        proposal.visibility is RollVisibility.HIDDEN,
                    )
                    if proposal.operation == Operation.HIDE.value
                    else ()
                ),
            ),
            source=("hidden" if proposal.visibility is RollVisibility.HIDDEN else "ai"),
            gm_cheating_at_roll=gm_cheating,
        )

    @staticmethod
    def _prepare_encounter(
        proposal: RollProposal,
        character: TurnCharacter,
        subjects: dict[tuple[str, str], TurnSubject],
    ) -> encounters.PreparedStart | None:
        """Validate an encounter operation before any die (issue #211 M2).
        Its legality against the tracked encounter is the service's, from the
        coordination the Turn read."""
        if proposal.operation in _ENTRY:
            return encounters.prepare_start(proposal, character, subjects)
        if character.index is None:
            raise AdjudicationRefusal(
                RefusalKind.MISSING_AUTHORITY,
                "the character's exact binding authority was not resolved",
            )
        certify(Operation(proposal.operation or ""), character.index)
        if proposal.encounter is not None:
            raise AdjudicationRefusal(
                RefusalKind.INVALID_SELECTION,
                f"{proposal.operation} names no combatants",
            )
        if proposal.operation == Operation.LEAVE_ENCOUNTER.value:
            encounters.leave_event(proposal)
        elif proposal.subject is not None:
            raise AdjudicationRefusal(
                RefusalKind.INVALID_SELECTION, "end_encounter names no subject"
            )
        return None

    def _resolve_encounter(
        self,
        proposal: RollProposal,
        character: TurnCharacter,
        dice_service: DiceService,
        gm_cheating: bool,
        subjects: dict[tuple[str, str], TurnSubject],
        coordination: TurnCoordination | None = None,
    ) -> ResolvedAdjudicationRecord:
        """An encounter operation's record and the event it applies. Start
        rolls every combatant's Initiative on the dice rails, and a join
        each arrival's, ranked in *coordination*'s order; end and leave roll
        nothing."""
        source: Literal["hidden", "ai"] = (
            "hidden" if proposal.visibility is RollVisibility.HIDDEN else "ai"
        )
        prepared = self._prepare_encounter(proposal, character, subjects)
        if prepared is not None:
            hidden = source == "hidden"
            rolled = encounters.roll_start(
                prepared, dice_service, coordination, hidden=hidden
            )
            rollers = tuple(r for g in prepared.groups for r in g.members)
            regained, provenance = (
                _persistent_rage(
                    character, dice_service, rolled.provenance_json(), hidden
                )
                if any(
                    r.kind == "character" and r.subject_id == character.subject_id
                    for r in rollers
                )
                else ((), rolled.provenance_json())
            )
            # #231 M2 (A-14): each companion roller's Persistent Rage is its
            # own, asked of the GameMaster (A-41), recorded under its id.
            theirs: dict[str, object] = {}
            fed: dict[str, object] = {}
            for ref in rollers:
                other = (subjects or {}).get((ref.kind, str(ref.subject_id)))
                if ref.kind != "character" or ref.subject_id == character.subject_id:
                    continue
                assert isinstance(other, TurnCharacter)
                effects, record = rage.initiative_regain(other, dice_service, hidden)
                regained = (*regained, *effects)
                if record is not None:
                    theirs[str(ref.subject_id)] = record
                # #231 M2: its Uncanny Metabolism, the GameMaster's (A-41).
                used, metabolized = metabolism.on_initiative(
                    other, dice_service, hidden
                )
                regained = (*regained, *used)
                if metabolized is not None:
                    fed[str(ref.subject_id)] = metabolized
            if theirs:
                provenance = json.dumps(
                    {**json.loads(provenance), "companion_persistent_rage": theirs},
                    sort_keys=True,
                )
            if fed:
                provenance = json.dumps(
                    {**json.loads(provenance), "companion_uncanny_metabolism": fed},
                    sort_keys=True,
                )
            return ResolvedAdjudicationRecord(
                check_label=proposal.check_label,
                visibility=proposal.visibility,
                expression=rolled.expression,
                raw_rolls=rolled.raw_rolls,
                modifiers_json=provenance,
                total=0,
                outcome="undetermined",
                sheet_effects=(
                    *_initiative_stops(rollers, character, subjects, hidden),
                    *regained,
                ),
                source=source,
                gm_cheating_at_roll=gm_cheating,
                encounter_event=rolled.event,
                tokens_bound=prepared.selection.tokens,
            )
        if proposal.operation == Operation.LEAVE_ENCOUNTER.value:
            event = encounters.leave_event(proposal)
        else:
            event = EncounterEvent(kind="end")
        return ResolvedAdjudicationRecord(
            check_label=proposal.check_label,
            visibility=proposal.visibility,
            expression="",
            raw_rolls=(),
            modifiers_json=json.dumps(
                {
                    "operation": proposal.operation,
                    "subject": (
                        proposal.subject.model_dump(mode="json")
                        if proposal.subject is not None
                        else None
                    ),
                },
                sort_keys=True,
            ),
            total=0,
            outcome="undetermined",
            sheet_effects=(),
            source=source,
            gm_cheating_at_roll=gm_cheating,
            encounter_event=event,
        )

    def _resolve_edge(
        self,
        proposal: RollProposal,
        character: TurnCharacter,
        dice_service: DiceService,
        gm_cheating: bool,
        subjects: dict[tuple[str, str], TurnSubject],
        coordination: TurnCoordination | None,
    ) -> ResolvedAdjudicationRecord:
        """An actor-turn edge; a dying subject's turn begins with its death
        save (contract G1). Every turn-bounded mastery effect this edge ends,
        on any subject the turn read, ends with it (contract G2). The
        coordination transition itself is validated and threaded by the
        service."""
        subject = _edge_subject(proposal, character, subjects)
        kind: Literal["begin", "end"] = (
            "begin" if proposal.operation == Operation.BEGIN_TURN.value else "end"
        )
        assert proposal.subject is not None
        edge = TurnEdge(kind=kind, subject=proposal.subject)
        source: Literal["hidden", "ai"] = (
            "hidden" if proposal.visibility is RollVisibility.HIDDEN else "ai"
        )
        steed: dict[str, object] | None = None
        if kind == "begin":
            # The Turn's earlier operations may have left it Bloodied since
            # the preflight: fail closed rather than skip the healing.
            _refuse_turn_start_features(subject)
            champion.preflight(subject, coordination, source == "hidden")
            prose_holds.refuse_turn_start(subject, (character, *subjects.values()))
            # Why a steed's turn is its own, kept with the edge (#231 M1).
            steed = created_turns.own_turn(
                proposal.subject,
                subject,
                (character, *subjects.values()),
                proposal.riding,
            )
        expired = _expired(proposal, character, subjects, coordination)
        if kind == "end" and coordination is not None and coordination.active:
            # #231 M2 gear: lit Oil with rounds left burns on past this edge.
            expired = (
                *expired,
                *hazards.burn_on(
                    expired,
                    (character, *subjects.values()),
                    coordination.active.instance,
                ),
            )
        recharges: list[dict[str, object]] = []
        regeneration: dict[str, object] | None = None
        if kind == "begin" and isinstance(subject, TurnCreature):
            # Regeneration, or the Troll's death, before any death save: the
            # save sees what it left (Codex, C21).
            regenerated, regeneration = damage.regenerate(subject)
            subject = with_effects(subject, list(regenerated))
            recharged, recharges = creature_effects.recharge(subject, dice_service)
            expired = (*expired, *regenerated, *recharged)
        burned: dict[str, object] | None = None
        # A death save is for a turn *started* at 0 Hit Points: Burning that
        # drops the subject now doesn't add one this turn.
        started_dying = kind == "begin" and lifecycle.dying(subject)
        if kind == "begin":
            # #231 M2 gear: Burning's typed damage recurs at the start of the
            # burning subject's turn, before any death save sees the result.
            scorched, burned = burning.at_turn_start(subject, dice_service)
            subject = with_effects(subject, scorched)
            expired = (*expired, *scorched)
        severed: list[troll_limbs.Severed] = []
        repeated: list[dict[str, object]] = []
        if kind == "end":
            # Loathsome Limbs, on every holder read: any turn's end can sever.
            active = coordination.active if coordination is not None else None
            severed = troll_limbs.at_turn_end(
                subjects.values(), active.instance if active is not None else 0
            )
            expired = (*expired, *(e for s in severed for e in s.effects))
            # #231 M2 martial: a save its condition repeats at the end of each
            # of its turns (Cunning Strike's Poison), rolled here by code.
            timed = riders.attested(proposal)
            riders.check_repeat_saves(subject, timed, "end")
            cleared, repeated = riders.repeat_saves(subject, dice_service, timed)
            expired = (*expired, *cleared)
        limbs: dict[str, object] = (
            {"loathsome_limbs": [s.record for s in severed]} if severed else {}
        )
        if kind == "end" and repeated:
            limbs["repeat_saves"] = repeated
        created = tuple(s.created for s in severed)
        dying = started_dying and lifecycle.dying(subject)
        # The death save is checked before the player is asked anything.
        death = lifecycle.prepare(subject) if dying else None
        # Heroic Rally, then Heroic Warrior's offer (CRD Issue 15d C24).
        started: tuple[SheetEffect, ...] = ()
        champion_record: dict[str, object] = {}
        if kind == "begin":
            started, champion_record = champion.begin(
                subject, coordination, dice_service, source == "hidden"
            )
        if death is not None:
            if started:
                # The player orders simultaneous turn-start effects: Heroic
                # Inspiration gained first can reroll this death save.
                now = with_effects(subject, list(started))
                if subject is character:
                    assert isinstance(now, TurnCharacter)  # noqa: S101
                    rerolls.bind(dice_service, now, subjects)
                else:
                    rerolls.bind(
                        dice_service,
                        character,
                        {**subjects, attacks.subject_key(subject): now},
                    )
            saved = lifecycle.roll(death, dice_service)
            outcomes: dict[str, _Outcome] = {
                "regained_hit_points": "critical_success",
                "stable": "success",
                "success": "success",
                "died": "failure",
                "failure": "failure",
            }
            outcome = outcomes[saved.outcome]
            if saved.chosen == 1:
                outcome = "critical_failure"
            provenance = saved.provenance_json()
            # What the turn start did before the death save is kept too: the
            # recharge d6 and the Regeneration read (an Oni held at 0 under
            # character treatment doesn't regenerate, then saves).
            before: dict[str, object] = {
                **({"recharge": recharges} if recharges else {}),
                **({"regeneration": regeneration} if regeneration else {}),
                **({"burning": burned} if burned else {}),
                **({"steed": steed} if steed else {}),
                **champion_record,
            }
            if before:
                provenance = json.dumps(
                    {**json.loads(provenance), **before}, sort_keys=True
                )
            return ResolvedAdjudicationRecord(
                check_label=proposal.check_label,
                visibility=proposal.visibility,
                expression=saved.prepared.expression,
                raw_rolls=saved.raw_rolls,
                modifiers_json=provenance,
                total=saved.total,
                dc=saved.prepared.rule.success_minimum,
                outcome=outcome,
                sheet_effects=(*expired, *started, *saved.effects),
                source=source,
                gm_cheating_at_roll=gm_cheating,
                turn_edge=edge,
            )
        return ResolvedAdjudicationRecord(
            check_label=proposal.check_label,
            visibility=proposal.visibility,
            expression="",
            raw_rolls=(),
            modifiers_json=json.dumps(
                {
                    "operation": proposal.operation,
                    "subject": proposal.subject.model_dump(mode="json"),
                    "recharge": recharges,
                    **({"regeneration": regeneration} if regeneration else {}),
                    **({"burning": burned} if burned else {}),
                    **({"steed": steed} if steed else {}),
                    **champion_record,
                    **limbs,
                },
                sort_keys=True,
            ),
            total=0,
            outcome="undetermined",
            sheet_effects=(*expired, *started),
            source=source,
            gm_cheating_at_roll=gm_cheating,
            turn_edge=edge,
            created=created,
        )

    def to_writer_view(
        self, record: ResolvedAdjudicationRecord, actor: UUID | None = None
    ) -> WriterAdjudicationView:
        """Produce a visibility-filtered WriterAdjudicationView from a record.

        For HIDDEN rolls: total, dc, and outcome are None. *actor*: the
        acting character's sheet id, whose damage alone is told as "you"
        (:func:`own_damage`); without it no damage is told.
        """
        if record.visibility is RollVisibility.HIDDEN:
            # check_label and player_facing_summary must not reveal the check
            # exists, its type, or any mechanical result (ADR-015 Decision 5).
            return WriterAdjudicationView(
                check_label="",
                visibility=record.visibility,
                player_facing_summary="The scene continues.",
                total=None,
                dc=None,
                outcome=None,
            )

        if record.contest_resolution is not None:
            return contests.writer_view(record)
        # An edge, an attestation or an encounter event: no number for the
        # Writer, beyond the shown Initiative rolls (:func:`initiative_line`).
        if not record.expression or record.encounter_event is not None:
            label = public_label(record)
            return WriterAdjudicationView(
                check_label=label,
                visibility=record.visibility,
                player_facing_summary=_with_damage(
                    initiative_line(record, actor) or label, record, actor
                )
                + _off_map_move(record),
                total=None,
                dc=None,
                outcome=None,
            )
        # A weapon attack's comparison target is the target's Armor Class: the
        # target's state, not the actor's, so the Writer gets the outcome only.
        target_state = json.loads(record.modifiers_json).get("operation") in (
            Operation.WEAPON_ATTACK.value,
            Operation.CREATURE_ATTACK.value,
        )
        dc = None if target_state else record.dc
        label = public_label(record)
        summary_parts = [f"{label}: rolled {record.total}"]
        if dc is not None:
            summary_parts.append(f"vs DC {dc}")
        if record.outcome not in (None, "undetermined"):
            summary_parts.append(f"— {record.outcome.replace('_', ' ')}")
        summary = _with_damage(", ".join(summary_parts), record, actor)
        if _sees_in_gray(record):
            # #231 M2 everyday: Darkvision in Darkness (rules-glossary.md:662).
            summary += (
                ". In the Darkness whoever sees by Darkvision sees only shades "
                "of gray: describe no color they could tell apart"
            )
        summary += _off_map_move(record)

        return WriterAdjudicationView(
            check_label=label,
            visibility=record.visibility,
            player_facing_summary=summary,
            total=record.total,
            dc=dc,
            outcome=record.outcome,
        )

    def compute_sheet_effects(
        self,
        record: ResolvedAdjudicationRecord,
        _character: TurnCharacter,
    ) -> tuple[SheetEffect, ...]:
        """Derive mechanical sheet mutations from a resolved record.

        v1: Returns the sheet_effects already embedded in the record.
        Effect computation requiring full encounter context (e.g. damage
        dice from a weapon attack hit) is assembled by the adjudication
        service in Phase 4 before constructing the ResolvedAdjudicationRecord.
        """
        return record.sheet_effects
