"""CRD Issue 15d (C16): the reward for a creature the Sojourner's character
defeated, its printed Experience Points (``monsters.md`` "Experience Points":
*"XP is awarded for defeating the monster in combat or otherwise neutralizing
it"*, the Game Master awarding it).

The GameMaster decides to award it; code proves the defeat and prices it at
the stat block's value, never an amount the GameMaster states. Proved only
when every one of these holds, read from what was
delivered, never from the creature's dead state, the story's prose or the
GameMaster's claim:

* the story has exactly one character, the killer (the reward itself is
  pooled per encounter and divided among the GameMaster's helpers by
  :mod:`.encounter_rewards`, which calls this for each defeat);
* the creature is this story's, under a current binding, dead now, and has
  not been paid for;
* a delivered ``weapon_attack`` record of that character, aimed at that
  creature and not hidden, itself set the creature's ``death_state`` dead:
  a ``rpg_roll_audit`` row of a Turn resolved without a sequence, or a record
  on the event ledger of a *completed* action-resolution sequence (a player's
  roll or a decision, such as declining a knockout, can complete it). A
  sequence still awaiting the Sojourner or its narration is provisional and
  never evidence; neither is a knockout, a fall, a failed death save or
  another creature's attack;
* the creature's template under its current binding is the one the attack
  certified (same digest), is reviewed for this reward
  (:data:`REVIEWED_TEMPLATES`), and states exactly one printed value with no
  in-lair alternative (the SRD defines no lair: held).

Every refusal is the same fixed text (:data:`REFUSAL`), naming no creature,
so a claim on a creature the Sojourner never saw reveals nothing about it.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.orm import Session

from afterworlds.ingestion.mechanical.representation import (
    CreatureExperiencePointsFact,
)
from afterworlds.models.enums import ActionResolutionStatus
from afterworlds.models.rpg import ResolvedAdjudicationRecord, SheetEffect
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    Operation,
    RefusalKind,
    certify_template,
)
from afterworlds.pipeline.rpg.defense import facts_of

logger = logging.getLogger(__name__)

#: Creature templates reviewed against the SRD text for this reward: an
#: ordinary death at 0 Hit Points (no trait that revives, delays or replaces
#: it) and no in-lair value. Widens only by such a review; a template outside
#: it is refused, so an unreviewed lifecycle trait can never be paid early.
REVIEWED_TEMPLATES = frozenset({"animals.wolf"})

REFUSAL = (
    "a creature's Experience Points are paid only for a creature the "
    "Sojourner's character was seen to kill with a weapon attack in a "
    "delivered Turn, once, under a reviewed stat block; this claim is not "
    "one, so none are paid"
)


@dataclass(frozen=True)
class CreatureReward:
    """A proven defeat and the printed value it pays."""

    creature_id: UUID
    template: str
    experience_points: int
    #: The delivered record that proved it, and the binding it was read under.
    evidence: dict[str, Any]


def _refuse(why: str) -> AdjudicationRefusal:
    # The reason is for the operator's log only: it names no creature.
    logger.info("creature reward refused: %s", why)
    return AdjudicationRefusal(RefusalKind.UNSUPPORTED_CAPABILITY, REFUSAL)


def _killed(
    provenance: dict[str, Any],
    visibility: str,
    effects: list[SheetEffect],
    creature_id: UUID,
) -> bool:
    """Whether a record is a visible weapon attack on *creature_id* whose
    own effects set it dead."""
    target = provenance.get("target")
    return (
        provenance.get("operation") == Operation.WEAPON_ATTACK.value
        and target == {"kind": "creature", "subject_id": str(creature_id)}
        and visibility != "hidden"
        and any(
            e.subject_kind == "creature"
            and e.subject_id == creature_id
            and e.target == "death_state"
            and e.operation == "set"
            and json.loads(e.value_json).get("dead") is True
            for e in effects
        )
    )


def _target_invisible(provenance: dict[str, Any]) -> bool:
    """Whether the attack recorded the Invisible condition against its roll:
    on the attacker's own side it is Advantage, so a Disadvantage source is
    the target's (``attacks.py`` condition sources)."""
    return any(
        str(s).startswith("glossary.invisible/")
        for s in provenance.get("disadvantage_sources", ())
    )


def _defeats(
    session: Session, story_id: UUID, sheet_id: UUID, creature_id: UUID
) -> list[dict[str, Any]]:
    """Every delivered record of *sheet_id*'s character killing the creature,
    as evidence (its source, identity and the template digest it certified)."""
    from afterworlds.persistence.orm.rpg import (
        ActionResolutionEventORM,
        ActionResolutionSequenceORM,
        RpgRollAuditORM,
    )

    found: list[dict[str, Any]] = []
    key = str(creature_id)
    # A Turn resolved without a sequence: its audit row is its record.
    for row in session.execute(
        sa.select(RpgRollAuditORM).where(
            RpgRollAuditORM.story_id == str(story_id),
            RpgRollAuditORM.sequence_id.is_(None),
            RpgRollAuditORM.character_id == str(sheet_id),
            RpgRollAuditORM.sheet_effects_json.contains(key),
        )
    ).scalars():
        provenance = json.loads(row.modifiers_json)
        effects = [
            SheetEffect.model_validate(e) for e in json.loads(row.sheet_effects_json)
        ]
        if _killed(provenance, row.visibility, effects, creature_id):
            found.append(
                {
                    "source": "rpg_roll_audit",
                    "audit_sequence": row.global_sequence,
                    "turn_id": row.turn_id,
                    "digest": (provenance.get("templates") or {}).get(
                        f"creature:{key}"
                    ),
                    "target_invisible": _target_invisible(provenance),
                }
            )
    # A completed sequence: each operation's record is on the event that
    # completed it, a roll or a decision. Its audit rows carry neither the
    # attack's provenance nor a decision, so the ledger is read instead.
    completed = sa.select(ActionResolutionSequenceORM.sequence_id).where(
        ActionResolutionSequenceORM.story_id == str(story_id),
        ActionResolutionSequenceORM.character_id == str(sheet_id),
        ActionResolutionSequenceORM.status == ActionResolutionStatus.COMPLETED.value,
    )
    for event in session.execute(
        sa.select(ActionResolutionEventORM).where(
            ActionResolutionEventORM.sequence_id.in_(completed),
            ActionResolutionEventORM.character_id == str(sheet_id),
            ActionResolutionEventORM.mechanical_provenance.contains(key),
        )
    ).scalars():
        for item in json.loads(event.mechanical_provenance).get("records", []):
            record = ResolvedAdjudicationRecord.model_validate(item["record"])
            provenance = json.loads(record.modifiers_json)
            if _killed(
                provenance,
                record.visibility.value,
                list(record.sheet_effects),
                creature_id,
            ):
                found.append(
                    {
                        "source": "action_resolution_events",
                        "sequence_id": event.sequence_id,
                        "event_id": event.event_id,
                        "digest": (provenance.get("templates") or {}).get(
                            f"creature:{key}"
                        ),
                        "target_invisible": _target_invisible(provenance),
                    }
                )
    return found


def paid(session: Session, creature_id: UUID) -> bool:
    """Whether *creature_id*'s defeat was already paid: by a C16 individual
    reward (no longer written) or an encounter settlement."""
    from afterworlds.persistence.orm.dnd5e_state import (
        RpgCreatureRewardORM,
        RpgXpSettlementCreatureORM,
    )

    return any(
        session.get(table, str(creature_id)) is not None
        for table in (RpgCreatureRewardORM, RpgXpSettlementCreatureORM)
    )


def creature_reward(
    session: Session, story_id: UUID, sheet_id: UUID, creature_id: UUID, *, now: str
) -> CreatureReward:
    """The reward *creature_id*'s defeat pays *sheet_id*'s character, or the
    fixed refusal (see the module docstring for what is proved)."""
    from afterworlds.persistence.orm.dnd5e_state import Dnd5eCharacterStateORM
    from afterworlds.services.dnd5e_state.turn import load_turn_creature

    characters = session.execute(
        sa.select(Dnd5eCharacterStateORM.sheet_id).where(
            Dnd5eCharacterStateORM.story_id == str(story_id)
        )
    ).all()
    if [c for (c,) in characters] != [str(sheet_id)]:
        raise _refuse("not a single-character story")
    if paid(session, creature_id):
        raise _refuse("already paid")
    try:
        creature = load_turn_creature(session, story_id, creature_id, now=now)
    except Exception as exc:  # noqa: BLE001 -- unknown, foreign or stale: one answer
        raise _refuse(f"creature not readable ({type(exc).__name__})") from None
    state = creature.stored.state
    template = state.template_record_key
    if state.death_state is None or not state.death_state.dead:
        raise _refuse("not dead")
    if template not in REVIEWED_TEMPLATES or creature.index is None:
        raise _refuse("template not reviewed")
    try:
        digest = certify_template(creature.index, template)
    except AdjudicationRefusal:
        raise _refuse("template not certifiable") from None
    printed = [
        f
        for f in facts_of(creature.index, template)
        if isinstance(f, CreatureExperiencePointsFact)
    ]
    if len(printed) != 1 or printed[0].in_lair is not None:
        raise _refuse("no single printed value without a lair variant")
    if printed[0].experience_points < 1:
        raise _refuse("prints no Experience Points")
    defeats = _defeats(session, story_id, sheet_id, creature_id)
    if len(defeats) != 1:
        raise _refuse(f"{len(defeats)} delivered killing weapon attacks")
    (defeat,) = defeats
    if defeat.pop("digest") != digest:
        raise _refuse("template changed since the defeat")
    binding = creature.stored.binding
    return CreatureReward(
        creature_id=creature_id,
        template=template,
        experience_points=printed[0].experience_points,
        evidence={
            **defeat,
            "template_digest": digest,
            "projection_uuid": str(binding.mechanical_projection_uuid),
            "override_set_uuid": str(binding.override_set_uuid),
        },
    )
