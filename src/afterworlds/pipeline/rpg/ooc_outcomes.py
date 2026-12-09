"""CRD Issue 15d, Owner decision on anomaly questions: an out-of-character
question about one unexpected outcome is answered by code, from the story's
own records, never from the question's theory and never by a model.

:func:`anomaly` reads the Sojourner's ordinary wording ("Why did I get only
25 XP? Was someone helping the wolf?", "Why did my 17 miss?"). Anything it
does not recognize is an ordinary OOC question and is left to the handler.
It takes only the publicly identifiable outcome from the question: its kind
(Experience Points or a roll), the first number the Sojourner names for it,
and for a roll whether it hit or missed. Guesses are never read, so a right
guess and a wrong one about the same outcome get byte-identical replies.

:func:`reply` resolves that one outcome among the public outcomes and returns
an :class:`Answer`: the typed :class:`OocVerdict` the records prove and its
fixed reply:

* public, explained from allowlisted facts only, saying what the check can
  and cannot prove;
* a verified hidden cause: :data:`HIDDEN`, the same text for every outcome;
* records that contradict each other: :data:`ERROR`, an Afterworlds error
  (the only verdict whose Turn Afterworlds pays for, ADR-013);
* not proved either way: :data:`UNVERIFIED`, never called intended;
* more than one public outcome fits: :data:`CLARIFY`.

Supported evidence: Experience Point awards (``rpg_sheet_advancements``) and
encounter settlements (``rpg_xp_settlements`` and its creature and share
rows), whose cause is public or hidden only by the ``disclosure`` code stored
when they were settled (``encounter_rewards`` "Disclosure"); a legacy
settlement or C16 solo reward has none and its cause is unverified. Rolls are
the public rolls of the story's latest Turn that recorded one, judged by
:func:`roll_evidence.read_turn_roll_evidence`. Reads only.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Any, Literal
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.orm import Session

from afterworlds.models.enums import OocVerdict
from afterworlds.pipeline.rpg.roll_evidence import (
    EvidenceBasis,
    RollEvidence,
    RollEvidenceState,
    read_turn_roll_evidence,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Answer:
    """The check's verdict on one outcome and the fixed reply for it."""

    verdict: OocVerdict
    text: str


def _public(text: str) -> Answer:
    return Answer(OocVerdict.PUBLIC, text)


HIDDEN = Answer(
    OocVerdict.HIDDEN,
    "That result is intended, and this story's records agree with it. "
    "Explaining why would reveal story information your character doesn't "
    "know, so I can't say more about it.",
)
ERROR = Answer(
    OocVerdict.ERROR,
    "This story's records for that result disagree with each other, so it "
    "looks like a platform error rather than something intended. Please "
    "report it; I can't change the result from here.",
)
UNVERIFIED = Answer(
    OocVerdict.UNVERIFIED,
    "I can't verify that result against this story's records, so I can't "
    "say why it came out that way.",
)
CLARIFY = Answer(
    OocVerdict.CLARIFY,
    "More than one recent result fits that. Which one do you mean? Tell me "
    "the number you saw and whether it hit or missed.",
)
UNAVAILABLE = Answer(
    OocVerdict.UNAVAILABLE,
    "I couldn't check this story's records just now, so I can't verify that "
    "result. Please ask again in a moment.",
)
NO_AWARD = Answer(
    OocVerdict.NO_RECORD,
    "No Experience Point award is recorded in this story yet, so there is "
    "nothing for me to check.",
)
_LIMIT = (
    " This confirms the arithmetic and the recorded result only: it doesn't "
    "re-judge which modifiers, target or rules applied, and it can't change "
    "the outcome."
)


@dataclass(frozen=True)
class Question:
    """The one public outcome a question names."""

    kind: Literal["xp", "roll"]
    number: int | None = None
    #: For a roll: ``success`` (hit, passed) or ``failure`` (missed, failed).
    outcome: Literal["success", "failure"] | None = None


_WHY = r"why|how come|how did|what happened|should(?:n'?t| have|'ve)"
#: An Experience Point complaint is also worded as a lack ("I only got 25
#: XP", "where is my XP?"); a roll question needs a "why" so a rules question
#: ("can I only attack once?") stays ordinary.
_CUE = re.compile(
    rf"\b({_WHY}|only|didn'?t|did not|haven'?t|have not|where(?:'s| is| are)|"
    r"wrong|missing|so (?:little|few|low))\b"
)
_ROLL_CUE = re.compile(rf"\b({_WHY})\b")
_XP = re.compile(r"\b(xp|exp|experience)\b")
_FAIL = re.compile(r"\b(miss|missed|fail|failed)\b")
_HIT = re.compile(r"\b(hit|succeed|succeeded|passed)\b")
_SELF = re.compile(r"\b(i|my)\b")
_NUM = re.compile(r"(?<![\d.])(\d{1,6})(?![\d.])")
_XP_NUM = re.compile(r"(?<![\d.])(\d{1,6})\s*(?:xp|exp|experience)\b")


def anomaly(text: str) -> Question | None:
    """The outcome an anomaly question asks about, or ``None`` for any other
    question. Pure: nothing is read."""
    low = text.lower()
    if not _CUE.search(low):
        return None
    if _XP.search(low):
        found = _XP_NUM.search(low) or _NUM.search(low)
        return Question("xp", int(found.group(1)) if found else None)
    fail, hit = _FAIL.search(low), _HIT.search(low)
    first = _NUM.search(low)
    if (
        not _ROLL_CUE.search(low)
        or not (fail or hit)
        or not (first or _SELF.search(low))
    ):
        return None
    # The earlier outcome word is the one asked about ("why did my 17 miss
    # when I hit before?").
    failed = fail is not None and (hit is None or fail.start() < hit.start())
    return Question(
        "roll",
        int(first.group(1)) if first else None,
        "failure" if failed else "success",
    )


def reply(session: Session, story_id: UUID, question: Question) -> Answer:
    """The verdict and fixed reply for *question* (module docstring)."""
    if question.kind == "xp":
        return _xp(session, story_id, question.number)
    return _roll(session, story_id, question)


# --- Experience Points ------------------------------------------------------


def _settlement_agrees(session: Session, settlement: Any) -> tuple[bool, list[Any]]:
    """Whether a settlement's own rows agree with policy B, and its shares."""
    from afterworlds.persistence.orm.dnd5e_state import (
        RpgXpSettlementCreatureORM,
        RpgXpShareORM,
    )

    sid = settlement.settlement_id
    shares = list(
        session.execute(
            sa.select(RpgXpShareORM).where(RpgXpShareORM.settlement_id == sid)
        ).scalars()
    )
    # The printed amounts as recorded when the fight was settled: never
    # priced again here.
    paid = session.execute(
        sa.select(sa.func.sum(RpgXpSettlementCreatureORM.experience_points)).where(
            RpgXpSettlementCreatureORM.settlement_id == sid
        )
    ).scalar()
    payload = settlement.payload or {}
    agrees = (
        settlement.helpers >= 1
        and settlement.share == settlement.pool // settlement.helpers
        and payload.get("decided") == "gamemaster"
        and payload.get("remainder")
        == settlement.pool - settlement.share * settlement.helpers
        and paid == settlement.pool
        and len(shares) == settlement.helpers
        and all(s.experience_points == settlement.share for s in shares)
    )
    return agrees, shares


def _cause(settlement: Any, amount: int, public: str) -> Answer:
    """The reply a consistent settlement's stored disclosure allows."""
    disclosure = (settlement.payload or {}).get("disclosure")
    if disclosure == "hidden":
        return HIDDEN
    if disclosure == "public":
        return _public(public)
    return _unverified_cause(amount)


def _unverified_cause(amount: int) -> Answer:
    return Answer(
        OocVerdict.UNVERIFIED,
        f"Your {amount} Experience Points are recorded and match your sheet, "
        "but this story's records can't verify why the award came out that "
        "way, so I can't explain it.",
    )


def _award(
    session: Session, event: Any, previous: Any, settlement: Any | None
) -> Answer:
    """The reply for one ``awarded`` event (*previous*: the award before it)."""
    from afterworlds.persistence.orm.dnd5e_state import RpgCreatureRewardORM

    p: dict[str, Any] = event.payload or {}
    amount, before, after = (
        p.get("amount"),
        p.get("experience_points_before"),
        p.get("experience_points_after"),
    )
    if (
        type(amount) is not int
        or type(before) is not int
        or type(after) is not int
        or amount < 1
        or after != before + amount
        or p.get("decided") != "gamemaster"
        or (
            previous is not None
            and (previous.payload or {}).get("experience_points_after") != before
        )
    ):
        return ERROR
    if p.get("basis") == "challenge" and settlement is None:
        return _public(
            f"Your {amount} Experience Points were the GameMaster's award for a "
            "challenge overcome. The rules leave the size of that award to the "
            "GameMaster, and the records match your sheet."
        )
    if p.get("basis") != "creatures":
        return UNVERIFIED
    if p.get("amount_from") == "stat_block" and settlement is None:
        # C16's solo reward (no longer written) recorded no disclosure: an
        # unseen foe cannot be ruled out, so its cause is never called public.
        rewards = list(
            session.execute(
                sa.select(RpgCreatureRewardORM.experience_points).where(
                    RpgCreatureRewardORM.event_id == event.event_id
                )
            ).scalars()
        )
        return ERROR if rewards != [amount] else _unverified_cause(amount)
    if p.get("amount_from") != "encounter_share" or settlement is None:
        return ERROR
    agrees, shares = _settlement_agrees(session, settlement)
    mine = [s for s in shares if s.sheet_id == event.sheet_id]
    if (
        not agrees
        or len(mine) != 1
        or mine[0].event_id != event.event_id
        or amount != settlement.share
        or p.get("encounter_id") != settlement.encounter_id
        or p.get("pool") != settlement.pool
        or p.get("helpers") != settlement.helpers
    ):
        return ERROR
    return _cause(
        settlement,
        amount,
        f"Your {amount} Experience Points are your share of that fight's "
        "reward. Each creature defeated there pays the Experience Points its "
        "stat block prints, and the fight's total is divided equally among "
        "everyone who helped, rounded down. The records match that and your "
        "sheet.",
    )


def _unpaid(session: Session, settlement: Any, sheet_id: str) -> Answer:
    """A settlement that gave the character nothing."""
    agrees, shares = _settlement_agrees(session, settlement)
    mine = [s for s in shares if s.sheet_id == sheet_id]
    if not agrees or any(s.event_id is not None for s in mine):
        return ERROR
    return _cause(
        settlement,
        0,
        (
            "Your character's share of that fight's Experience Points rounded "
            "down to nothing: the fight's total is divided equally among "
            "everyone who helped. The records match that."
            if mine
            else "The GameMaster didn't count your character among those who "
            "helped in that fight, so its Experience Points went to those who "
            "did. The records match that."
        ),
    )


def _xp(session: Session, story_id: UUID, number: int | None) -> Answer:
    from afterworlds.persistence.crud.session_state import (
        get_rpg_session_state_by_story,
    )
    from afterworlds.persistence.orm.dnd5e_state import (
        RpgSheetAdvancementORM,
        RpgXpSettlementORM,
    )
    from afterworlds.services.dnd5e_state import service

    rpg = get_rpg_session_state_by_story(session, story_id)
    if rpg is None or rpg.character_sheet_id is None:
        return UNVERIFIED
    sheet_id = str(rpg.character_sheet_id)
    events = list(
        session.execute(
            sa.select(RpgSheetAdvancementORM)
            .where(
                RpgSheetAdvancementORM.story_id == str(story_id),
                RpgSheetAdvancementORM.kind == "awarded",
            )
            .order_by(RpgSheetAdvancementORM.sequence)
        ).scalars()
    )
    by_turn = {
        s.turn_id: s
        for s in session.execute(
            sa.select(RpgXpSettlementORM).where(
                RpgXpSettlementORM.story_id == str(story_id)
            )
        ).scalars()
    }
    # Each award, then each settlement that paid the character nothing, in
    # the order they were recorded.
    candidates: list[tuple[str, int | None, Any]] = []
    for i, event in enumerate(events):
        candidates.append(
            (event.recorded_at, (event.payload or {}).get("amount"), (i, event))
        )
    paid_turns = {e.turn_id for e in events}
    for turn, settlement in by_turn.items():
        if turn not in paid_turns:
            candidates.append((settlement.recorded_at, 0, settlement))
    candidates.sort(key=lambda c: c[0])
    if number is not None:
        # The latest award of the amount the Sojourner names.
        candidates = [c for c in candidates if c[1] == number]
        if not candidates:
            return UNVERIFIED
    if not candidates:
        return NO_AWARD
    found = candidates[-1][2]
    if not isinstance(found, tuple):
        return _unpaid(session, found, sheet_id)
    i, event = found
    answer = _award(
        session, event, events[i - 1] if i else None, by_turn.get(event.turn_id)
    )
    if answer != ERROR and i == len(events) - 1:
        # The latest award must be the sheet's total.
        xp = service.read_character(session, rpg.character_sheet_id).state
        if xp.experience_points != (event.payload or {}).get("experience_points_after"):
            return ERROR
    return answer


# --- rolls ------------------------------------------------------------------

_WORDS = {
    "success": "succeeded",
    "critical_success": "succeeded as a critical success",
    "failure": "failed",
    "critical_failure": "failed as a critical failure",
}


def _latest_turn(session: Session, story_id: UUID) -> UUID | None:
    """The story's latest Turn that recorded a public roll."""
    from afterworlds.persistence.orm.rpg import RpgRollAuditORM

    found = session.execute(
        sa.select(RpgRollAuditORM.turn_id)
        .where(
            RpgRollAuditORM.story_id == str(story_id),
            RpgRollAuditORM.visibility.in_(("player", "shown")),
            RpgRollAuditORM.expression != "",
        )
        .order_by(RpgRollAuditORM.global_sequence.desc())
        .limit(1)
    ).scalar()
    return None if found is None else UUID(found)


def _fits(evidence: RollEvidence, question: Question) -> bool:
    facts = evidence.facts
    assert facts is not None  # noqa: S101 -- callers filter
    if question.number not in (None, facts.total, *(facts.player_dice or ())):
        return False
    if question.outcome is None:
        return True
    return facts.outcome.endswith(question.outcome)


def _roll(session: Session, story_id: UUID, question: Question) -> Answer:
    # shortcut: only the latest Turn with a public roll is searched, the one
    # an ordinary "why did my 17 miss?" names; widen if players ask about
    # older Turns.
    turn = _latest_turn(session, story_id)
    if turn is None:
        return UNVERIFIED
    rolls = read_turn_roll_evidence(session, story_id=story_id, turn_id=turn)
    fits = [r for r in rolls if r.facts is not None and _fits(r, question)]
    if not fits:
        unproven = [r for r in rolls if r.facts is None]
        # The Turn's one public roll is the one asked about, even unproven.
        return _roll_reply(rolls[0]) if len(rolls) == 1 and unproven else UNVERIFIED
    replies = {_roll_reply(r) for r in fits}
    return replies.pop() if len(replies) == 1 else CLARIFY


def _roll_reply(evidence: RollEvidence) -> Answer:
    if evidence.state is RollEvidenceState.INTENDED_HIDDEN:
        return HIDDEN
    if evidence.state is RollEvidenceState.CONFIRMED_INCONSISTENCY:
        return ERROR
    facts = evidence.facts
    if evidence.state is not RollEvidenceState.PUBLIC or facts is None:
        return UNVERIFIED
    result = _WORDS.get(facts.outcome, "came out as recorded")
    if evidence.basis is EvidenceBasis.NO_TARGET:
        return _public(
            "That roll had no target number to beat, so it has no pass or "
            "fail; the records match it." + _LIMIT
        )
    if evidence.basis is EvidenceBasis.NATURAL_FACE:
        return _public(
            f"That roll {result} on the die's natural face, which the rules "
            "decide whatever the total; the records match it." + _LIMIT
        )
    if facts.total is None:  # a roll the GameMaster made and showed you
        target = f" against DC {facts.dc}" if facts.dc is not None else ""
        return _public(f"That roll {result}{target}; the records match it." + _LIMIT)
    if facts.dc is not None:
        return _public(
            f"Your total of {facts.total} against DC {facts.dc} {result}. Your "
            f"dice and the modifiers you were shown make {facts.total}, and "
            f"that total against DC {facts.dc} gives this result." + _LIMIT
        )
    return _public(
        f"Your attack total of {facts.total} {result} against the target's "
        f"Armor Class. Your dice and the modifiers you were shown make "
        f"{facts.total}, and the recorded result follows from that total "
        "against the target's Armor Class, which isn't shown to players." + _LIMIT
    )


def answer(session: Session, story_id: UUID, text: str) -> Answer | None:
    """The verdict and fixed reply to *text*, or ``None`` when it is not an
    anomaly question. A failure to read the records is :data:`UNAVAILABLE`,
    never a guess and never the ordinary handler."""
    question = anomaly(text)
    if question is None:
        return None
    try:
        return reply(session, story_id, question)
    except Exception:  # noqa: BLE001 -- the Sojourner still gets a safe reply
        logger.exception("rpg ooc anomaly check failed")
        return UNAVAILABLE
