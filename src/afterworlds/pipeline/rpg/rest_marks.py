"""Executed rest interruptions, recorded as they happen — CRD Issue 15d (#231).

When the application itself rolls a character's Initiative or deals it
damage, and that character has a running rest (:class:`RestEpisode`), the
same record stops the rest: one absolute ``rest_anchors`` set naming the
event. Code, not the GameMaster, says that the rest was interrupted and by
what; the GameMaster later attests only how long was rested before it
(:mod:`.rest`). Models only, so the damage and encounter paths can import it.
"""

from __future__ import annotations

from typing import Literal

from afterworlds.models.dnd5e_state import Dnd5eCharacterState, RestEvent
from afterworlds.models.rpg import SheetEffect
from afterworlds.services.dnd5e_state.turn import TurnSubject

__all__ = ["stopped"]


def stopped(
    subject: TurnSubject | None,
    event: RestEvent,
    *,
    regain_waits: Literal["ask", "regain_expended_uses"] | None = None,
    metabolism_waits: Literal["ask", "use"] | None = None,
) -> tuple[SheetEffect, ...]:
    """The effect recording *event* stopping *subject*'s running rest (a
    character's or a creature's), or nothing: no rest, a rest not running,
    or one already stopped (the first executed event stands). *regain_waits*
    also marks Persistent Rage's regain as waiting on the interruption's
    settlement, and how (the first mark stands); *metabolism_waits* the
    same for Uncanny Metabolism (#231 M2)."""
    if subject is None:
        return ()
    anchors = subject.stored.state.rest_anchors
    episode = None if anchors is None else anchors.episode
    if anchors is None or episode is None or episode.status != "running":
        return ()
    update: dict[str, object] = {}
    if episode.stopped_by is None:
        update["stopped_by"] = event
    if regain_waits is not None and episode.regain_waits is None:
        update["regain_waits"] = regain_waits
    if metabolism_waits is not None and episode.metabolism_waits is None:
        update["metabolism_waits"] = metabolism_waits
    if not update:
        return ()
    marked = anchors.model_copy(update={"episode": episode.model_copy(update=update)})
    return (
        SheetEffect(
            target="rest_anchors",
            operation="set",
            value_json=marked.model_dump_json(),
            subject_kind=(
                "character"
                if isinstance(subject.stored.state, Dnd5eCharacterState)
                else "creature"
            ),
            subject_id=subject.subject_id,
        ),
    )
