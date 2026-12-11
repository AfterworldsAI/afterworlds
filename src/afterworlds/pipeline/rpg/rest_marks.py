"""Executed rest interruptions, recorded as they happen — CRD Issue 15d (#231).

When the application itself rolls a character's Initiative or deals it
damage, and that character has a running rest (:class:`RestEpisode`), the
same record stops the rest: one absolute ``rest_anchors`` set naming the
event. Code, not the GameMaster, says that the rest was interrupted and by
what; the GameMaster later attests only how long was rested before it
(:mod:`.rest`). Models only, so the damage and encounter paths can import it.
"""

from __future__ import annotations

from afterworlds.models.dnd5e_state import Dnd5eCharacterState, RestEvent
from afterworlds.models.rpg import SheetEffect
from afterworlds.services.dnd5e_state.turn import TurnSubject

__all__ = ["stopped"]


def stopped(subject: TurnSubject | None, event: RestEvent) -> tuple[SheetEffect, ...]:
    """The effect recording *event* stopping *subject*'s running rest, or
    nothing: a creature, no rest, a rest not running, or one already stopped
    (the first executed event stands)."""
    if subject is None or not isinstance(subject.stored.state, Dnd5eCharacterState):
        return ()
    anchors = subject.stored.state.rest_anchors
    episode = None if anchors is None else anchors.episode
    if anchors is None or episode is None:
        return ()
    if episode.status != "running" or episode.stopped_by is not None:
        return ()
    marked = anchors.model_copy(
        update={"episode": episode.model_copy(update={"stopped_by": event})}
    )
    return (
        SheetEffect(
            target="rest_anchors",
            operation="set",
            value_json=marked.model_dump_json(),
            subject_kind="character",
            subject_id=subject.subject_id,
        ),
    )
