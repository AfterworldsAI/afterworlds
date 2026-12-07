"""RPG sheet revision after setup -- the advancement and repair owner of
CRD Issue 15d, acceptance criterion 2.

Setup creates a character through ``rpg_setup``; this is the path that
changes one afterwards (a level gained, a maximum or its evidence repaired).
Persistent state stays with the CRD Issue 2b character service: this module
judges the revision's legality under the sheet's own current binding and
then calls it. A refused revision writes nothing, so the last valid state and
its revision stand. Callers own the transaction.

No route or UI calls this yet: the product has no level-up or sheet-repair
surface.
"""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.orm import Session

from afterworlds.models.dnd5e_state import Dnd5eCharacterState
from afterworlds.pipeline.rpg import sheet_legality
from afterworlds.services.dnd5e_state import service as character_service
from afterworlds.services.dnd5e_state.authority import authority_index, require_current
from afterworlds.services.dnd5e_state.errors import InvalidStateError, StateFailure
from afterworlds.services.dnd5e_state.store import StoredCharacter

__all__ = ["hit_point_problems", "revise_character"]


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
    failures = sheet_legality.revision_failures(index, stored.state, state)
    if failures:
        raise InvalidStateError(failures)
    return character_service.update_character(
        session, sheet_id, state, expected_revision=expected_revision, now=now
    )
