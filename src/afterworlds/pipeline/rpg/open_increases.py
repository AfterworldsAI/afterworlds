"""Play reads no ability score an unrecorded mandatory increase could raise --
CRD Issue 15d (#231) M1 AC2 ("for an existing character with missing
provenance, request the needed evidence or choice before the affected
operation").

A background's increase (``character-creation.md``:162) or a held feat's
(Ability Score Improvement, Grappler) that the sheet does not record would
read as not taken: a score, and every modifier from it, too low. The sheet
offers that choice (:func:`.feat_legality.choices`, via the sheet review);
play refuses, before any die, an operation that reads an ability the open
increase may raise, naming the choice. Other abilities read as usual.

Only the open increases are computed (``feat_legality._open_increases``), not
the sheet's full choice list (its feat options scan every record), so the
guard is cheap on the hot path. Sheet, setup and repair readers keep calling
:func:`.grants.ability_score` directly, so a staged choice never blocks them.
"""

from __future__ import annotations

from afterworlds.ingestion.mechanical.representation import AbilityScore
from afterworlds.models.dnd5e_state import Dnd5eCharacterState
from afterworlds.pipeline.rpg import grants
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.services.dnd5e_state.authority import AuthorityIndex

__all__ = ["ability_score", "refuse_open_increase"]


def refuse_open_increase(
    index: AuthorityIndex, state: Dnd5eCharacterState, ability: AbilityScore
) -> None:
    """Refuse when an increase the sheet must still record may raise
    *ability* (one whose pattern is untyped: whatever the ability)."""
    # Lazy: feat_legality reaches checks (via mastery_legality), which reads this.
    from afterworlds.pipeline.rpg import feat_legality

    for fault in feat_legality._open_increases(index, state):
        choice = fault.choice
        if choice is None:
            raise AdjudicationRefusal(
                RefusalKind.MISSING_AUTHORITY,
                f"{fault.failure.detail}, so {ability.value} cannot be read",
            )
        # An option key ends with its amounts, "<ability>=<n>,..." (``_picked``).
        # shortcut: a score already at the increase's cap still refuses; read
        # the cap here if an M2+ build reaches 20 with an increase still open.
        if any(
            ability.value
            in {p.split("=")[0] for p in o.key.rsplit(":", 1)[-1].split(",")}
            for o in choice.options
        ):
            raise AdjudicationRefusal(
                RefusalKind.MISSING_STATE,
                f"{choice.source} gives an ability score increase the sheet does "
                f"not record, and {ability.value} is one it may raise; make the "
                "choice on the sheet first",
            )


def ability_score(
    index: AuthorityIndex, state: Dnd5eCharacterState, ability: AbilityScore
) -> tuple[int, tuple[str, ...]]:
    """:func:`.grants.ability_score` for play: refused first while an open
    increase may raise *ability*."""
    refuse_open_increase(index, state, ability)
    return grants.ability_score(index, state, ability)
