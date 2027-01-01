"""CRD Issue 15d (#231 policy B): an encounter's Experience Points, pooled and
divided equally among the party members who helped.

Attribution is the GameMaster's; proof, amounts and completeness are code's.
The GameMaster states, each with a private rationale, every creature the
party materially defeated (``killed``, or ``neutralized`` while alive),
whoever struck the last blow; every party member who materially helped: the
story's character, a companion or any other ally, support that dealt no
damage included, one that fell in the fight (even to the party's own blow)
included; and every other creature that died in the fight (``excluded``):
one an independent side alone overcame, or one that fell without helping.
An excluded creature is neither priced nor paid. Who dealt a death, and the
side a map drew a token on, never decide which. Code does the rest, from
delivered records only:

* the encounter is an *ended* one not yet settled, read from its logged
  edges (``rpg_turn_edges``: its start, joins and end), whose roster holds
  every named creature and helper and in which every defeat is proved. Any
  such encounter may be settled, the newest first, so a later fight never
  strands an earlier one;
* every named subject is named once, no defeated creature is a helper, and
  none is the party's companion (an open association with the story's
  character or party): an ally's death earns no one anything;
* a defeat is proved and priced by :func:`creature_rewards.creature_reward`:
  a death whose operation ran within the encounter (bound to it when
  resolved; an older record, only by Turns strictly inside its start and
  end Turns), whoever caused it, however
  the roll was shown, or the GameMaster's determination that a living
  creature was neutralized. A creature whose earlier defeat was paid is
  defeated again only as a threat the GameMaster determines was renewed
  (``renewed``), in an encounter that began after that defeat's;
* a creature helper that is dead died within the encounter (a dead roster
  entry earns nothing), to whoever's blow;
* an excluded creature has a delivered death within the encounter;
* the claim leaves out no casualty (:func:`_casualty`): a combatant, not a
  companion, whose kill within the encounter would pay, whoever dealt it,
  hidden or not. Such a claim is refused, nothing is written, and a
  corrected claim may follow;
* the share is the pool divided by the number of helpers, rounded down once.

The settlement carries a private ``record`` of all of it (the rationales,
the encounter's edges and window, each defeat's evidence, each exclusion and
its death records, the combatants left unnamed) for later review; only the
character's own share reaches the player.

Every refusal is :data:`creature_rewards.REFUSAL`, naming no creature; the
reason is logged for the operator only.

**Disclosure** (CRD Issue 15d, anomaly questions). Whether the character
knows the settlement's material cause (who was defeated, who helped) is
recorded with it as ``disclosure``, so an out-of-character question about the
award is answered without guessing. Nothing seen or unseen at Initiative
proves it: what was secret when it happened may since have been revealed,
and the reverse. It is read only from the GameMaster's explicit
``knowledge`` judgment on each defeat and on each helper other than the
character, anchored in the story:

* ``hidden``: the GameMaster judged at least one of them unknown to the
  character;
* ``known``: every one of them is judged known;
* ``unknown``: any other case (a judgment left out). Never read as either.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.orm import Session

from afterworlds.models.rpg import CharacterKnowledge, ExperienceAwardProposal
from afterworlds.pipeline.rpg import creature_rewards
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind

logger = logging.getLogger(__name__)

Recipient = tuple[Literal["character", "creature"], UUID]
Disclosure = Literal["known", "hidden", "unknown"]


@dataclass(frozen=True)
class Encounter:
    """An ended encounter, from its logged edges."""

    encounter_id: UUID
    combatants: frozenset[Recipient]
    #: The Turns that logged its start and its end, and those edges'
    #: per-story sequence numbers.
    start_turn_id: str
    end_turn_id: str
    start_sequence: int
    end_sequence: int


@dataclass(frozen=True)
class EncounterSettlement:
    """A settled encounter: what each defeat paid and how it is shared."""

    encounter_id: UUID
    #: The pooled defeats, by creature id.
    rewards: tuple[creature_rewards.CreatureReward, ...]
    #: The GameMaster's helpers, sorted.
    helpers: tuple[Recipient, ...]
    pool: int
    share: int
    #: The GameMaster's claim, which delivery proves again.
    claim: ExperienceAwardProposal
    #: The private account kept for review (see the module docstring).
    record: dict[str, Any]

    @property
    def remainder(self) -> int:
        return self.pool - self.share * len(self.helpers)


class _NotHere(Exception):
    """This encounter cannot be settled so; the message is the reason."""


def _refuse(why: str) -> AdjudicationRefusal:
    logger.info("encounter settlement refused: %s", why)
    return AdjudicationRefusal(
        RefusalKind.UNSUPPORTED_CAPABILITY, creature_rewards.REFUSAL
    )


def ended_encounters(session: Session, story_id: UUID) -> list[Encounter]:
    """The story's ended encounters, newest first, each with every combatant
    that started in it or joined it, from its logged edges."""
    from afterworlds.persistence.orm.dnd5e_state import RpgTurnEdgeORM

    current: dict[str, Any] | None = None
    ended: list[Encounter] = []
    for edge in session.execute(
        sa.select(RpgTurnEdgeORM)
        .where(
            RpgTurnEdgeORM.story_id == str(story_id),
            RpgTurnEdgeORM.kind.in_(("start_encounter", "join", "end_encounter")),
        )
        .order_by(RpgTurnEdgeORM.sequence)
    ).scalars():
        if edge.kind in ("start_encounter", "join"):
            assert edge.payload is not None
            if edge.kind == "start_encounter":
                current = {
                    "id": UUID(edge.payload["encounter_id"]),
                    "combatants": set(),
                    "turn": edge.turn_id,
                    "sequence": edge.sequence,
                }
            assert current is not None  # a join is logged only inside one
            current["combatants"].update(
                (e["subject"]["kind"], UUID(e["subject"]["subject_id"]))
                for e in edge.payload["order"]
            )
        elif edge.kind == "end_encounter" and current is not None:
            ended.append(
                Encounter(
                    encounter_id=current["id"],
                    combatants=frozenset(current["combatants"]),
                    start_turn_id=current["turn"],
                    end_turn_id=edge.turn_id,
                    start_sequence=current["sequence"],
                    end_sequence=edge.sequence,
                )
            )
            current = None
    return ended[::-1]


def _within(session: Session, encounter: Encounter) -> Callable[[dict[str, Any]], bool]:
    """Whether a death record (:func:`creature_rewards.death_records`) ran
    within *encounter*: the encounter its operation was bound to when it was
    resolved. A record older than that binding is placed by its delivering
    Turns only where that is certain: every one strictly after the Turn that
    started it and strictly before the Turn that ended it, by their
    timestamps (the order the repository reads a story's Turns in). The
    start and end Turns themselves cannot order an unbound operation
    against the edge (it may have run before the start or after the end),
    so a record delivered in either is not within it, and an unknown Turn
    is not either."""
    start, end = _stamp(session, encounter.start_turn_id), _stamp(
        session, encounter.end_turn_id
    )

    def within(record: dict[str, Any]) -> bool:
        if "in_encounter" in record:
            return bool(record["in_encounter"] == str(encounter.encounter_id))
        if start is None or end is None:
            return False
        stamps = [_stamp(session, t) for t in record["turn_ids"]]
        return bool(stamps) and all(s is not None and start < s < end for s in stamps)

    return within


def _stamp(session: Session, turn_id: str) -> datetime | None:
    from afterworlds.persistence.orm.node import TurnORM

    found = session.execute(
        sa.select(TurnORM.timestamp).where(TurnORM.turn_id == turn_id)
    ).scalar_one_or_none()
    return None if found is None else datetime.fromisoformat(found)


def _follows(
    session: Session, encounter: Encounter
) -> Callable[[dict[str, Any]], bool]:
    """Whether *encounter* began after an earlier paid defeat
    (:func:`creature_rewards.paid_defeats`): after the edge that ended that
    defeat's encounter, or, for a former individual reward, after the Turn
    that paid it. A renewed threat is a new defeat in a later encounter,
    never the earlier one again."""

    def follows(prior: dict[str, Any]) -> bool:
        if "end_edge_sequence" in prior:
            return bool(encounter.start_sequence > prior["end_edge_sequence"])
        paid_at = _stamp(session, prior["turn_id"])
        start = _stamp(session, encounter.start_turn_id)
        return paid_at is not None and start is not None and paid_at < start

    return follows


def _companions(session: Session, story_id: UUID) -> frozenset[UUID]:
    """The creatures with an open association to the story's character or
    to one of its parties: the party's own."""
    from afterworlds.persistence.orm.dnd5e_state import (
        Dnd5eCreatureAssociationORM,
        Dnd5eCreatureORM,
    )

    return frozenset(
        UUID(c)
        for (c,) in session.execute(
            sa.select(Dnd5eCreatureAssociationORM.creature_id)
            .join(
                Dnd5eCreatureORM,
                Dnd5eCreatureORM.creature_id == Dnd5eCreatureAssociationORM.creature_id,
            )
            .where(
                Dnd5eCreatureORM.story_id == str(story_id),
                Dnd5eCreatureAssociationORM.ended_at.is_(None),
            )
        )
    )


def _settled(session: Session, story_id: UUID, encounter_id: UUID) -> bool:
    from afterworlds.persistence.orm.dnd5e_state import RpgXpSettlementORM

    return (
        session.query(RpgXpSettlementORM)
        .filter_by(story_id=str(story_id), encounter_id=str(encounter_id))
        .first()
        is not None
    )


def _settle_in(
    session: Session,
    story_id: UUID,
    sheet_id: UUID,
    encounter: Encounter,
    claim: ExperienceAwardProposal,
    companions: frozenset[UUID],
    *,
    now: str,
) -> EncounterSettlement:
    """*claim* settled in *encounter*, or :class:`_NotHere`."""
    from afterworlds.services.dnd5e_state import service

    within = _within(session, encounter)
    follows = _follows(session, encounter)
    rewards = []
    for defeat in sorted(claim.defeated, key=lambda d: str(d.subject_id)):
        try:
            rewards.append(
                creature_rewards.creature_reward(
                    session,
                    story_id,
                    defeat.subject_id,
                    defeat.outcome,
                    within=within,
                    now=now,
                    renewed=defeat.renewed,
                    follows=follows,
                )
            )
        except creature_rewards.Unproved as exc:
            raise _NotHere(f"a defeat is not proved ({exc})") from None
    named = set(_named(claim))
    for kind, subject_id in sorted(encounter.combatants - named, key=_key):
        if kind == "creature" and _casualty(
            session, story_id, subject_id, companions, within, now=now
        ):
            raise _NotHere("a casualty is left out")
    excluded = []
    for other in sorted(claim.excluded, key=lambda x: str(x.subject_id)):
        records = creature_rewards.death_records(session, story_id, other.subject_id)
        if not any(within(r) for r in records):
            raise _NotHere("an excluded creature did not die within the encounter")
        excluded.append(
            {
                "kind": other.kind,
                "subject_id": str(other.subject_id),
                "rationale": other.rationale,
                "records": records,
            }
        )
    helpers: list[dict[str, Any]] = []
    for helper in sorted(claim.helpers, key=lambda h: (h.kind, str(h.subject_id))):
        dead = False
        if helper.kind == "creature":
            state = service.read_creature(session, helper.subject_id).state
            dead = state.death_state is not None and state.death_state.dead
            if dead:
                records = creature_rewards.death_records(
                    session, story_id, helper.subject_id
                )
                if not records or not all(within(r) for r in records):
                    raise _NotHere("a helper was dead outside the encounter")
        helpers.append(
            {
                "kind": helper.kind,
                "subject_id": str(helper.subject_id),
                "contribution": helper.contribution,
                "companion": helper.subject_id in companions,
                "dead": dead,
                "knowledge": _knowledge(helper.knowledge),
            }
        )
    ordered = tuple(sorted(((h.kind, h.subject_id) for h in claim.helpers), key=_key))
    pool = sum(r.experience_points for r in rewards)
    share = pool // len(ordered)
    by_id = {d.subject_id: d for d in claim.defeated}
    record = {
        "schema": 1,
        "decided": "gamemaster",
        "reason": claim.reason,
        "character_sheet_id": str(sheet_id),
        "encounter": {
            "encounter_id": str(encounter.encounter_id),
            "start_turn_id": encounter.start_turn_id,
            "end_turn_id": encounter.end_turn_id,
            "start_edge_sequence": encounter.start_sequence,
            "end_edge_sequence": encounter.end_sequence,
            "roster": [
                {"kind": k, "subject_id": str(s)}
                for k, s in sorted(encounter.combatants, key=_key)
            ],
        },
        "defeated": [
            {
                "kind": "creature",
                "subject_id": str(r.creature_id),
                "outcome": r.outcome,
                "occurrence": r.occurrence,
                "rationale": by_id[r.creature_id].rationale,
                "knowledge": _knowledge(by_id[r.creature_id].knowledge),
                "template": r.template,
                "experience_points": r.experience_points,
                "evidence": r.evidence,
            }
            for r in rewards
        ],
        "helpers": helpers,
        "excluded": excluded,
        "unnamed": [
            {"kind": k, "subject_id": str(s)}
            for k, s in sorted(encounter.combatants - named, key=_key)
        ],
        "pool": pool,
        "divisor": len(ordered),
        "share": share,
        "remainder": pool - share * len(ordered),
        "disclosure": disclosure(claim, sheet_id),
    }
    return EncounterSettlement(
        encounter_id=encounter.encounter_id,
        rewards=tuple(rewards),
        helpers=ordered,
        pool=pool,
        share=share,
        claim=claim,
        record=record,
    )


def _casualty(
    session: Session,
    story_id: UUID,
    creature_id: UUID,
    companions: frozenset[UUID],
    within: Callable[[dict[str, Any]], bool],
    *,
    now: str,
) -> bool:
    """Whether *creature_id*, a combatant the claim leaves out, is a casualty
    whose disposition is the GameMaster's to state: not a companion (never
    priced) and its kill within the encounter would pay unnamed
    (:func:`creature_rewards.creature_reward`, so not a renewal), whoever
    dealt it. Who struck it, and the side a map drew it on, decide
    nothing."""
    if creature_id in companions:
        return False
    try:
        creature_rewards.creature_reward(
            session, story_id, creature_id, "killed", within=within, now=now
        )
    except creature_rewards.Unproved:
        return False
    return True


def _named(claim: ExperienceAwardProposal) -> list[Recipient]:
    """Every subject the claim names, in order, repeats kept."""
    return [
        *((h.kind, h.subject_id) for h in claim.helpers),
        *((d.kind, d.subject_id) for d in claim.defeated),
        *((x.kind, x.subject_id) for x in claim.excluded),
    ]


def _knowledge(knowledge: CharacterKnowledge | None) -> dict[str, Any] | None:
    return None if knowledge is None else knowledge.model_dump()


def _key(recipient: Recipient) -> tuple[str, str]:
    return recipient[0], str(recipient[1])


def disclosure(claim: ExperienceAwardProposal, sheet_id: UUID) -> Disclosure:
    """Whether the character knows the settlement's cause, from the
    GameMaster's ``knowledge`` judgments only (module docstring). The
    character's own help is its own to know; a classed companion's part is
    judged like any other helper's (#231 M2, A-29)."""
    judged = [d.knowledge for d in claim.defeated] + [
        h.knowledge
        for h in claim.helpers
        if not (h.kind == "character" and h.subject_id == sheet_id)
    ]
    if any(k is not None and not k.known for k in judged):
        return "hidden"
    return "known" if all(k is not None for k in judged) else "unknown"


def encounter_settlement(
    session: Session,
    story_id: UUID,
    sheet_id: UUID,
    claim: ExperienceAwardProposal,
    *,
    now: str,
) -> EncounterSettlement:
    """*claim* settled in the newest ended, unsettled encounter of the story
    that it proves in, or the fixed refusal (see the module docstring)."""
    if claim.basis != "creatures":
        raise _refuse("not an encounter reward")
    named = _named(claim)
    if len(set(named)) != len(named):
        raise _refuse("a combatant is named twice")
    companions = _companions(session, story_id)
    if any(d.subject_id in companions for d in claim.defeated):
        raise _refuse("a defeated creature is the party's companion")
    encounters = ended_encounters(session, story_id)
    if not encounters:
        raise _refuse("no ended encounter")
    candidates = [
        e
        for e in encounters
        if set(named) <= e.combatants
        and not _settled(session, story_id, e.encounter_id)
    ]
    if not candidates:
        raise _refuse("no unsettled ended encounter has every named combatant")
    from afterworlds.services.companions import open_companions

    party = {sheet_id, *open_companions(session, story_id)}
    if any(h.kind == "character" and h.subject_id not in party for h in claim.helpers):
        # #231 M2 (A-24): a share goes only to the hero or an open companion.
        raise _refuse("a character helper is not in the party")
    first: str | None = None
    for encounter in candidates:
        try:
            return _settle_in(
                session, story_id, sheet_id, encounter, claim, companions, now=now
            )
        except _NotHere as exc:
            first = first or str(exc)
    assert first is not None
    raise _refuse(first)
