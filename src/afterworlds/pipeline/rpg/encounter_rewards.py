"""CRD Issue 15d (#231 policy B): an encounter's Experience Points, pooled and
divided equally among the party members who helped.

The GameMaster names the helpers: every party member who materially helped,
nondamaging support included, the story's character and any stat-block
companion alike. Code does the rest, from delivered records only:

* the encounter is the story's most recently *ended* one, read from its
  logged edges (``rpg_turn_edges``: its start, joins and end), and it is
  settled once;
* every helper is one of its combatants (the story's character or a
  creature), named once, and never a creature the character is recorded as
  killing (that is a foe: it is pooled, not paid);
* the pool is every other combatant that is dead now and not yet paid for,
  each proved and priced by :func:`creature_rewards.creature_reward` (a kill
  by the character's own delivered, visible weapon attack, under a reviewed
  stat block). One that cannot be proved refuses the whole settlement rather
  than being forfeited, since the encounter settles once;
* the share is the pool divided by the number of helpers, rounded down once.

Every refusal is :data:`creature_rewards.REFUSAL`, naming no creature; the
reason is logged for the operator only.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from sqlalchemy.orm import Session

from afterworlds.pipeline.rpg import creature_rewards
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind

logger = logging.getLogger(__name__)

Recipient = tuple[Literal["character", "creature"], UUID]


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

    @property
    def remainder(self) -> int:
        return self.pool - self.share * len(self.helpers)


def _refuse(why: str) -> AdjudicationRefusal:
    logger.info("encounter settlement refused: %s", why)
    return AdjudicationRefusal(
        RefusalKind.UNSUPPORTED_CAPABILITY, creature_rewards.REFUSAL
    )


def last_ended_encounter(
    session: Session, story_id: UUID
) -> tuple[UUID, frozenset[Recipient]] | None:
    """The story's most recently ended encounter and every combatant that
    started in it or joined it, from its logged edges; ``None`` if none."""
    from afterworlds.services.dnd5e_state.coordination import logged

    current: tuple[UUID, set[Recipient]] | None = None
    ended: tuple[UUID, frozenset[Recipient]] | None = None
    for _, edge in logged(session, story_id):
        if edge.kind in ("start_encounter", "join"):
            assert edge.payload is not None
            if edge.kind == "start_encounter":
                current = (UUID(edge.payload["encounter_id"]), set())
            assert current is not None  # a join is logged only inside one
            current[1].update(
                (e["subject"]["kind"], UUID(e["subject"]["subject_id"]))
                for e in edge.payload["order"]
            )
        elif edge.kind == "end_encounter" and current is not None:
            ended, current = (current[0], frozenset(current[1])), None
    return ended


def encounter_settlement(
    session: Session,
    story_id: UUID,
    sheet_id: UUID,
    helpers: tuple[Recipient, ...],
    *,
    now: str,
) -> EncounterSettlement:
    """The settlement of the story's last ended encounter among *helpers*,
    or the fixed refusal (see the module docstring for what is proved)."""
    from afterworlds.persistence.orm.dnd5e_state import RpgXpSettlementORM
    from afterworlds.services.dnd5e_state import service

    encounter = last_ended_encounter(session, story_id)
    if encounter is None:
        raise _refuse("no ended encounter")
    encounter_id, combatants = encounter
    if (
        session.query(RpgXpSettlementORM)
        .filter_by(story_id=str(story_id), encounter_id=str(encounter_id))
        .first()
        is not None
    ):
        raise _refuse("encounter already settled")
    named = set(helpers)
    if not helpers or len(named) != len(helpers) or not named <= combatants:
        raise _refuse("helpers are not distinct combatants of the encounter")
    if any(
        kind == "creature"
        and creature_rewards._defeats(session, story_id, sheet_id, h)  # noqa: SLF001
        for kind, h in named
    ):
        raise _refuse("a helper is a creature the character killed")
    rewards = []
    for kind, creature_id in sorted(combatants - named, key=str):
        if kind != "creature" or creature_rewards.paid(session, creature_id):
            continue
        state = service.read_creature(session, creature_id).state
        if state.death_state is None or not state.death_state.dead:
            continue  # alive: knocked out, fled or yielded (held)
        try:
            rewards.append(
                creature_rewards.creature_reward(
                    session, story_id, sheet_id, creature_id, now=now
                )
            )
        except AdjudicationRefusal:
            raise _refuse("a defeated combatant's reward is not proved") from None
    if not rewards:
        raise _refuse("no defeated creature to pay for")
    pool = sum(r.experience_points for r in rewards)
    ordered = tuple(sorted(named, key=lambda h: (h[0], str(h[1]))))
    return EncounterSettlement(
        encounter_id=encounter_id,
        rewards=tuple(rewards),
        helpers=ordered,
        pool=pool,
        share=pool // len(ordered),
    )
