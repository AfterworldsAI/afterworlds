"""A Primal Knowledge specialty (a recorded domain) in play -- CRD Issue 15d
(#231).

Owner ruling: the narrower the specialty's subject (its ``domain``), the
deeper the character's knowledge of it. On a matching subject the GameMaster
grants that depth, including what the character already knows without a
roll; ordinary
uncertainty still calls for an ordinary check with the usual skill modifier
(Expertise included, exactly as usual). No bonus, Advantage, doubling or
automatic success, and what the character could not know stays hidden.

The domain is the Sojourner's own words (one printable line, at most 60
characters, as ``SkillSpecialization`` admits). It reaches the GameMaster only as a
JSON string inside the GameMaster-only scene (:mod:`.scene`), and never the
Writer: the Writer's view is code's fixed text for the GameMaster's depth.
"""

from __future__ import annotations

from afterworlds.models.dnd5e_state import Dnd5eCharacterState
from afterworlds.models.rpg import RollVisibility, WriterAdjudicationView
from afterworlds.pipeline.rpg.proficiency_legality import PRIMAL_KNOWLEDGE

__all__ = ["recall_view", "specialties"]

_DEPTH: dict[str, str] = {
    "broad": "a sound working knowledge of its common facts",
    "focused": "a detailed knowledge, less common facts included",
    "narrow": "a deep, specific knowledge, down to fine details a generalist "
    "would miss",
}


def specialties(state: Dnd5eCharacterState) -> tuple[dict[str, str], ...]:
    """Each Primal Knowledge domain the sheet records
    (``skill_specializations``): its ``skill`` and the Sojourner's
    ``domain``, as data. A forgone choice (no skill, no domain) is none."""
    return tuple(
        {"skill": s.skill.value, "domain": s.domain}
        for s in state.skill_specializations or ()
        if s.source == PRIMAL_KNOWLEDGE and s.skill is not None and s.domain
    )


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
