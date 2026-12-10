"""A Primal Knowledge specialty in play -- CRD Issue 15d (#231).

Owner ruling: the narrower the specialty's subject, the deeper the
character's knowledge of it. On a matching subject the GameMaster grants that
depth, including what the character already knows without a roll; ordinary
uncertainty still calls for an ordinary check with the usual skill modifier
(Expertise included, exactly as usual). No bonus, Advantage, doubling or
automatic success, and what the character could not know stays hidden.

The subject is the Sojourner's own words. It reaches the GameMaster only as a
JSON string inside the GameMaster-only scene (:mod:`.scene`), and never the
Writer: the Writer's view is code's fixed text for the GameMaster's depth.
"""

from __future__ import annotations

from afterworlds.models.dnd5e_state import Dnd5eCharacterState
from afterworlds.models.rpg import RollVisibility, WriterAdjudicationView

__all__ = ["recall_view", "specialties"]

_DEPTH: dict[str, str] = {
    "broad": "a sound working knowledge of its common facts",
    "focused": "a detailed knowledge, less common facts included",
    "narrow": "a deep, specific knowledge, down to fine details a generalist "
    "would miss",
}


def specialties(state: Dnd5eCharacterState) -> tuple[dict[str, str], ...]:
    """Each Primal Knowledge specialty the sheet records: ``skill`` and the
    Sojourner's ``subject``, as data.

    The persisted representation is being built on
    ``crd-15d/primal-specialization`` and is not committed yet, so no sheet
    records one: no specialty is shown and every recall is refused."""
    return ()


def recall_view(depth: str) -> WriterAdjudicationView:
    """The Writer's view of a recall: fixed text for *depth*, and nothing of
    the subject or the GameMaster's reasons."""
    return WriterAdjudicationView(
        check_label="Primal Knowledge",
        visibility=RollVisibility.SHOWN,
        player_facing_summary=(
            "What the Sojourner's character asks about falls within their "
            f"Primal Knowledge specialty: they already know it, with {_DEPTH[depth]}"
            ". Narrate what they know, without a roll. It settles nothing "
            "uncertain and nothing the character could not know; leave those "
            "out."
        ),
    )
