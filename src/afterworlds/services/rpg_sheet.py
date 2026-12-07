"""RPG sheet revision after setup -- the advancement and repair owner of
CRD Issue 15d, acceptance criterion 2.

Setup creates a character through ``rpg_setup``; this is the path that
changes one afterwards (a level gained, a maximum or its evidence repaired).
Persistent state stays with the CRD Issue 2b character service: this module
judges the revision's legality under the sheet's own current binding and
then calls it. A refused revision writes nothing, so the last valid state and
its revision stand. Callers own the transaction.

The player's surface (``api/routes/rpg_sheet.py``) is :func:`review` and
:func:`repair`. A repair takes only the evidence a sheet does not record yet;
the maximum is computed here, and no other field of the sheet can change
through it. :func:`revise_character` replaces a whole state and stays
internal: it judges Hit Points only, so it is never handed a player's sheet.

No level can be gained yet: see :func:`advancement_blockers`.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.orm import Session

from afterworlds.models.dnd5e_state import Dnd5eCharacterState, HitPointGain
from afterworlds.persistence.crud.session_state import get_rpg_session_state_by_story
from afterworlds.pipeline.rpg import sheet_legality
from afterworlds.services.dnd5e_state import service as character_service
from afterworlds.services.dnd5e_state.authority import (
    AuthorityIndex,
    authority_index,
    require_current,
)
from afterworlds.services.dnd5e_state.errors import (
    AffectedEventsPendingError,
    FailureCode,
    InvalidStateError,
    StaleRevisionError,
    StateFailure,
    SubjectNotFoundError,
)
from afterworlds.services.dnd5e_state.shared_changes import blocking_events
from afterworlds.services.dnd5e_state.store import StoredCharacter

__all__ = [
    "EvidenceAsk",
    "RepairProposal",
    "SheetReview",
    "advancement_blockers",
    "hit_point_problems",
    "repair",
    "review",
    "revise_character",
]

_LEVEL_ADVANCEMENT = ("character_creation.level_advancement", "character_advancement")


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


# ---------------------------------------------------------------------------
# The player's surface
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class EvidenceAsk:
    """The evidence one level needs on a sheet that records none."""

    level: int
    class_record_key: str
    #: ``None`` for the level that takes the class's level 1 amount.
    die: str | None
    #: Whether the bound rules permit the fixed value instead of a roll.
    fixed_allowed: bool


@dataclass(frozen=True)
class RepairProposal:
    """What a repair would change. Nothing else on the sheet moves."""

    maximum_from: int
    maximum_to: int
    current_from: int
    current_to: int
    #: The recorded reduction of the maximum (0 when none); never changed.
    #: Current Hit Points are capped at ``maximum_to`` less this.
    maximum_reduction: int


@dataclass(frozen=True)
class SheetReview:
    stored: StoredCharacter
    #: Why the stored maximum is illegal or not established; empty when legal.
    problems: tuple[StateFailure, ...]
    #: Evidence to supply, when the sheet records none and the rules are stated.
    asks: tuple[EvidenceAsk, ...]
    #: The repair the recorded evidence already determines, if any.
    proposal: RepairProposal | None
    #: Why no level can be gained now (player-facing sentences).
    advancement_blockers: tuple[str, ...]


def advancement_blockers(index: AuthorityIndex) -> tuple[str, ...]:
    """Why a character cannot gain a level under *index*. Never empty yet.

    The source's only rule: the GameMaster awards Experience Points, and a
    level is reached when their total equals or exceeds the Character
    Advancement table's number (``rules-glossary.md`` "Experience Points",
    ``character-creation.md`` "Level Advancement"). Neither half exists here:
    the table is prose in every recorded successor, and no operation awards
    Experience Points. A player never awards their own level, so advancement
    stays closed until both exist (CRD Issue 15d, Surfaced for the Owner).
    """
    table = index.component(*_LEVEL_ADVANCEMENT)
    reasons = []
    if table is None or not table.facts:
        reasons.append(
            "A level is gained when Experience Points reach the Character "
            "Advancement table's total. This story's Rules Package states "
            "that table only as text, so the game cannot check it."
        )
    reasons.append(
        "Experience Points are awarded by the GameMaster, and nothing in play "
        "awards them yet. A player cannot award their own level."
    )
    return tuple(reasons)


def _load(
    session: Session, story_id: UUID, *, now: str
) -> tuple[StoredCharacter, AuthorityIndex]:
    rpg = get_rpg_session_state_by_story(session, story_id)
    if rpg is None:
        raise SubjectNotFoundError(f"no RPG session state for story {story_id}")
    stored = character_service.read_character(session, rpg.character_sheet_id)
    require_current(session, stored.binding, now=now)
    return stored, authority_index(session, stored.binding, now=now)


def _asks(index: AuthorityIndex, state: Dnd5eCharacterState) -> tuple[EvidenceAsk, ...]:
    rules = sheet_legality.hit_point_rules(index)
    if rules is None or state.hit_point_gains is not None:
        return ()
    return tuple(
        EvidenceAsk(
            level=number,
            class_record_key=key,
            die=(
                None
                if number == rules.level_1_at_character_level or key not in rules.dice
                else rules.dice[key].value
            ),
            fixed_allowed=key in rules.fixed,
        )
        for number, key in enumerate(state.level_history or (), start=1)
    )


def _repaired(
    index: AuthorityIndex,
    stored: Dnd5eCharacterState,
    evidence: tuple[HitPointGain, ...] | None,
) -> Dnd5eCharacterState:
    """*stored* with its missing evidence recorded and its maximum set to
    the one its build states. Only ``hit_point_gains`` and ``hit_points``
    differ from *stored*; current Hit Points move only when they exceed the
    corrected maximum less any recorded ``maximum_reduction``
    (``rules-glossary.md`` "Hit Points"; the same effective maximum
    ``pipeline/rpg/damage.py`` reads).

    Refused when that effective maximum would be 0 or less: the source says
    a creature whose Hit Point maximum reaches 0 dies
    (``playing-the-game.md`` "Instant Death"), and whether a sheet
    correction may commit that death or must be held for the GameMaster is
    undecided (CRD Issue 15d, Surfaced for the Owner). A living sheet with
    no Hit Points to have is never written."""
    state = stored
    if evidence is not None:
        if stored.hit_point_gains is not None:
            raise InvalidStateError(
                (
                    StateFailure(
                        FailureCode.INCONSISTENT,
                        "hit_point_gains",
                        "this sheet already records how its Hit Points were "
                        "gained; recorded evidence is kept as recorded",
                    ),
                )
            )
        state = stored.model_copy(update={"hit_point_gains": evidence})
    maximum, failures = sheet_legality.stated_maximum(index, state)
    if maximum is None:
        raise InvalidStateError(failures)
    assert state.hit_points is not None
    reduction = state.hit_points.maximum_reduction or 0
    effective = maximum - reduction
    if effective <= 0:
        raise InvalidStateError(
            (
                StateFailure(
                    FailureCode.INCONSISTENT,
                    "hit_points.maximum_reduction",
                    f"the build states a Hit Point maximum of {maximum}, and "
                    f"an effect in play has reduced this character's maximum "
                    f"by {reduction}. Correcting the sheet would leave a "
                    "maximum of 0 or less, which the rules treat as death; a "
                    "sheet correction cannot decide that. The sheet stays as "
                    "it is until the reduction ends",
                ),
            )
        )
    hit_points = state.hit_points.model_copy(
        update={
            "maximum": maximum,
            "current": min(state.hit_points.current, effective),
        }
    )
    return state.model_copy(update={"hit_points": hit_points})


def _proposal(
    before: Dnd5eCharacterState, after: Dnd5eCharacterState
) -> RepairProposal:
    assert before.hit_points is not None and after.hit_points is not None
    return RepairProposal(
        maximum_from=before.hit_points.maximum,
        maximum_to=after.hit_points.maximum,
        current_from=before.hit_points.current,
        current_to=after.hit_points.current,
        maximum_reduction=after.hit_points.maximum_reduction or 0,
    )


def review(session: Session, story_id: UUID, *, now: str) -> SheetReview:
    """The story's character as its player may revise it: what is wrong with
    the Hit Point maximum, the evidence to supply, and the repair on offer."""
    stored, index = _load(session, story_id, now=now)
    problems = sheet_legality.hit_point_failures(index, stored.state)
    proposal = None
    if problems and stored.state.hit_point_gains is not None:
        try:
            proposal = _proposal(stored.state, _repaired(index, stored.state, None))
        except InvalidStateError as refused:
            # Not established is in ``problems`` already; a repair refused
            # for another reason (a reduction) is added, so the player reads why.
            problems += tuple(f for f in refused.failures if f not in problems)
    return SheetReview(
        stored=stored,
        problems=problems,
        asks=_asks(index, stored.state),
        proposal=proposal,
        advancement_blockers=advancement_blockers(index),
    )


def repair(
    session: Session,
    story_id: UUID,
    evidence: tuple[HitPointGain, ...] | None,
    *,
    expected_revision: int,
    confirm: bool,
    now: str,
) -> RepairProposal:
    """Supply the evidence the sheet lacks and store the maximum its build
    states. With *confirm* false nothing is written: the proposal is what
    confirming the same request at the same revision would do.

    Refused, with nothing written, when the revision the player reviewed is
    no longer current, when an unresolved roll or turn of the story is still
    using the sheet, when evidence is offered for levels that already record
    it, when the maximum cannot be established, or when nothing would change.
    """
    stored, index = _load(session, story_id, now=now)
    if stored.revision != expected_revision:
        raise StaleRevisionError(
            f"the sheet is at revision {stored.revision}, not {expected_revision}"
        )
    if blocking_events(session, {str(story_id)}):
        raise AffectedEventsPendingError(
            "finish the roll or turn in progress before changing the sheet"
        )
    state = _repaired(index, stored.state, evidence)
    assert state.hit_points is not None and stored.state.hit_points is not None
    # A repair corrects the maximum or records its evidence; it is not a way
    # to move current Hit Points alone.
    if (
        state.hit_point_gains == stored.state.hit_point_gains
        and state.hit_points.maximum == stored.state.hit_points.maximum
    ):
        raise InvalidStateError(
            (
                StateFailure(
                    FailureCode.INCONSISTENT,
                    "hit_points.maximum",
                    "the Hit Point maximum is already the one this build states",
                ),
            )
        )
    if confirm:
        revise_character(
            session,
            stored.sheet_id,
            state,
            expected_revision=expected_revision,
            now=now,
        )
    return _proposal(stored.state, state)
