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
* more than one public outcome fits: :data:`CLARIFY`; for an award, also an
  award question that names no amount, or an amount several awards gave
  with no "latest"/"first" to pick one: :data:`WHICH_AWARD`, answered by a
  short follow-up (:func:`question`).

Supported evidence: Experience Point awards (``rpg_sheet_advancements``) and
encounter settlements (``rpg_xp_settlements`` and its creature and share
rows). A settlement is checked key by key against its own private record
(schema 1, ``encounter_rewards._settle_in``), and each paid amount against
the value its stat block prints under the binding recorded with it. Its
cause is explained only when the GameMaster judged every part of it known
to the character, and kept secret only when judged unknown to it
(``encounter_rewards`` "Disclosure"); anything else, a C16 solo reward or a
settlement whose amounts cannot be read again included, is unverified. A
consistent ledger is never called a valid ruling: the reply says what it
checked. Rolls are
the public rolls of the story's latest Turn that recorded one, judged by
:func:`roll_evidence.read_turn_roll_evidence`. Reads only.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from datetime import UTC, datetime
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
#: An award question that names no award, or an amount more than one award
#: gave with no timing to pick one: never another award's verdict.
WHICH_AWARD = Answer(
    OocVerdict.CLARIFY,
    "Which award do you mean? Tell me how many Experience Points it gave you "
    "(0 if it gave you none) and, if more than one gave you that many, "
    "whether you mean the latest or the first.",
)
#: Not a verdict: the safe message of the pipeline error a check that raised
#: becomes (ADR-013: a failed pipeline is never delivered or charged).
UNAVAILABLE = (
    "I couldn't check this story's records just now, so I can't verify that "
    "result. Please ask again in a moment."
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

_XP_LIMIT = (
    " This checks the recorded amounts and the arithmetic only: it doesn't "
    "re-judge which creatures counted as defeated or who helped, and it can't "
    "change the award."
)


@dataclass(frozen=True)
class Question:
    """The one public outcome a question names."""

    kind: Literal["xp", "roll"]
    number: int | None = None
    #: For a roll: ``success`` (hit, passed) or ``failure`` (missed, failed).
    outcome: Literal["success", "failure"] | None = None
    #: For an award: which of several with the amount named.
    when: Literal["latest", "first"] | None = None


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
_LATEST = re.compile(r"\b(last|latest|most recent|newest)\b")
_FIRST = re.compile(r"\b(first|earliest|oldest)\b")
_NONE = re.compile(r"\b(none|nothing|zero)\b")


def _when(low: str) -> Literal["latest", "first"] | None:
    if _LATEST.search(low):
        return "latest"
    return "first" if _FIRST.search(low) else None


def _amount(low: str) -> int | None:
    found = _XP_NUM.search(low) or _NUM.search(low)
    if found:
        return int(found.group(1))
    return 0 if _NONE.search(low) else None


def anomaly(text: str) -> Question | None:
    """The outcome an anomaly question asks about, or ``None`` for any other
    question. Pure: nothing is read."""
    low = text.lower()
    if not _CUE.search(low):
        return None
    if _XP.search(low):
        found = _XP_NUM.search(low) or _NUM.search(low)
        return Question("xp", int(found.group(1)) if found else None, when=_when(low))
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


def _may_follow_up(low: str) -> bool:
    # shortcut: a follow-up is a short answer to WHICH_AWARD; a longer one is
    # left ordinary OOC. Widen if players answer in longer sentences.
    return len(low) <= 80 and (_amount(low) is not None or _when(low) is not None)


def may_ask(text: str) -> bool:
    """Whether *text* could be an anomaly question or a follow-up naming the
    award one asked about. Pure: an ordinary question opens no session."""
    return anomaly(text) is not None or _may_follow_up(text.lower())


def question(session: Session, story_id: UUID, text: str) -> Question | None:
    """The outcome *text* asks about: :func:`anomaly`, or, when the story's
    latest Turn was :data:`WHICH_AWARD`, the award a short follow-up names
    from that visible exchange (an amount, "none", "the latest"). Reads only
    the story's own transcript, never a hidden record."""
    from afterworlds.persistence.crud.node import list_turns_by_story

    found = anomaly(text)
    low = text.lower()
    named = found is not None and (found.kind != "xp" or found.number is not None)
    if named or not _may_follow_up(low):
        return found
    previous = list_turns_by_story(session, story_id, limit=1, newest_first=True)
    if not previous or previous[0].assistant_output != WHICH_AWARD.text:
        return found
    # "The latest one" keeps the amount the Sojourner named before.
    number = _amount(low)
    if number is None:
        number = _amount(previous[0].user_input.lower())
    if number is None:
        return found
    return Question("xp", number, when=_when(low))


def reply(session: Session, story_id: UUID, question: Question) -> Answer:
    """The verdict and fixed reply for *question* (module docstring)."""
    if question.kind == "xp":
        return _xp(session, story_id, question.number, question.when)
    return _roll(session, story_id, question)


# --- Experience Points ------------------------------------------------------


def _printed(session: Session, defeat: dict[str, Any]) -> bool | None:
    """Whether a paid defeat's amount is the value its stat block prints under
    the binding recorded when it was settled: ``None`` when that cannot be
    read again (an older record without the whole binding, or an authority
    no longer replayable), never a guess."""
    from afterworlds.models.rules_package import RulesPackageBinding
    from afterworlds.pipeline.rpg.creature_rewards import printed_experience_points
    from afterworlds.services.dnd5e_state.authority import authority_index

    evidence = defeat.get("evidence") or {}
    try:
        binding = RulesPackageBinding(
            package_uuid=evidence["package_uuid"],
            release_version=evidence["release_version"],
            mechanical_projection_uuid=evidence["projection_uuid"],
            override_set_uuid=evidence["override_set_uuid"],
        )
        index = authority_index(session, binding, now=datetime.now(UTC).isoformat())
        digest, printed = printed_experience_points(index, defeat["template"])
    except Exception:  # noqa: BLE001 -- unreadable is unverified, not an error
        logger.info("rpg ooc anomaly: a printed amount could not be read again")
        return None
    return bool(
        digest == evidence.get("template_digest")
        and printed == defeat.get("experience_points")
    )


def _disclosure(record: dict[str, Any]) -> str | None:
    """The disclosure the record's own ``knowledge`` judgments make
    (``encounter_rewards.disclosure``), or ``None`` for a record that keeps
    none."""
    if "disclosure" not in record:
        return None
    hero = record.get("character_sheet_id")
    judged = [d.get("knowledge") for d in record["defeated"]] + [
        h.get("knowledge")
        for h in record["helpers"]
        # #231 M2 (A-29): only the hero's own help is its own to know.
        if not (h["kind"] == "character" and h["subject_id"] == hero)
    ]
    if any(k is not None and k.get("known") is not True for k in judged):
        return "hidden"
    return "known" if all(k is not None for k in judged) else "unknown"


def _settlement_agrees(
    session: Session, settlement: Any, sheet_id: str
) -> tuple[bool | None, list[Any]]:
    """Whether a settlement's rows agree with its private record (schema 1,
    ``encounter_rewards._settle_in``) and with policy B, and its shares.
    ``None``: they agree but a printed amount cannot be read again."""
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
    paid = {
        (c.creature_id, c.occurrence): c
        for c in session.execute(
            sa.select(RpgXpSettlementCreatureORM).where(
                RpgXpSettlementCreatureORM.settlement_id == sid
            )
        ).scalars()
    }
    record = settlement.payload or {}
    try:
        defeated = {(d["subject_id"], d["occurrence"]): d for d in record["defeated"]}
        helpers = {(h["kind"], h["subject_id"]) for h in record["helpers"]}
        pool, divisor, share = record["pool"], record["divisor"], record["share"]
        recipients = {
            ("character", s.sheet_id) if s.sheet_id else ("creature", s.creature_id)
            for s in shares
        }
        agrees = (
            record["schema"] == 1
            and record["decided"] == "gamemaster"
            and record["character_sheet_id"] == sheet_id
            and record["encounter"]["encounter_id"] == settlement.encounter_id
            and len(defeated) == len(record["defeated"]) >= 1
            and len(helpers) == len(record["helpers"]) == divisor >= 1
            and pool == settlement.pool
            and divisor == settlement.helpers
            and share == settlement.share == pool // divisor
            and record["remainder"] == pool - share * divisor
            # The amounts as recorded when the fight was settled, each paid
            # row the record's own.
            and pool == sum(d["experience_points"] for d in defeated.values())
            and set(paid) == set(defeated)
            and all(
                c.experience_points == defeated[k]["experience_points"]
                and c.evidence
                == {
                    **defeated[k]["evidence"],
                    "template": defeated[k]["template"],
                    "outcome": defeated[k]["outcome"],
                }
                for k, c in paid.items()
            )
            and len(shares) == divisor
            and recipients == helpers
            and all(s.experience_points == share for s in shares)
            and record.get("disclosure") == _disclosure(record)
        )
    except (KeyError, TypeError, ZeroDivisionError, AttributeError):
        agrees = False
    if not agrees:
        return False, shares
    # Then each amount against what its stat block prints under its binding.
    printed = [_printed(session, d) for d in defeated.values()]
    if False in printed:
        return False, shares
    return (None if None in printed else True), shares


def _cause(settlement: Any, agrees: bool | None, amount: int, public: str) -> Answer:
    """The reply a consistent settlement allows: explained only when the
    GameMaster judged every part of its cause known to the character and
    every amount was read again; secret only when judged so."""
    disclosure = (settlement.payload or {}).get("disclosure")
    if agrees is None:
        return _unverified_cause(amount)
    if disclosure == "hidden":
        return HIDDEN
    if disclosure == "known":
        return _public(public + _XP_LIMIT)
    return _unverified_cause(amount)


def _unverified_cause(amount: int) -> Answer:
    what = (
        f"Your {amount} Experience Points are recorded"
        if amount
        else "That fight's reward is recorded"
    )
    return Answer(
        OocVerdict.UNVERIFIED,
        f"{what} and the records agree, but they can't verify why it came "
        "out that way, so I can't explain it.",
    )


def _award(
    session: Session, event: Any, previous: Any, settlements: dict[str, Any]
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
    if p.get("basis") == "challenge" and "amount_from" not in p:
        return _public(
            f"Your {amount} Experience Points were the GameMaster's award for a "
            "challenge overcome. The rules leave the size of that award to the "
            "GameMaster, and the records agree."
        )
    if p.get("basis") != "creatures":
        return UNVERIFIED
    if p.get("amount_from") == "stat_block":
        # C16's solo reward (no longer written) recorded no judgment of what
        # the character knows: its cause is never explained.
        rewards = list(
            session.execute(
                sa.select(RpgCreatureRewardORM.experience_points).where(
                    RpgCreatureRewardORM.event_id == event.event_id
                )
            ).scalars()
        )
        return ERROR if rewards != [amount] else _unverified_cause(amount)
    if p.get("amount_from") != "encounter_share":
        return ERROR
    if "settlement_id" not in p:
        # An award settled before the private record was kept.
        return _unverified_cause(amount)
    settlement = settlements.get(p["settlement_id"])
    if settlement is None or settlement.turn_id != event.turn_id:
        return ERROR
    agrees, shares = _settlement_agrees(session, settlement, event.sheet_id)
    mine = [s for s in shares if s.sheet_id == event.sheet_id]
    if (
        agrees is False
        or len(mine) != 1
        or mine[0].event_id != event.event_id
        or amount != settlement.share
    ):
        return ERROR
    return _cause(
        settlement,
        agrees,
        amount,
        f"Your {amount} Experience Points are your share of that fight's "
        "reward: the Experience Points printed for each creature defeated "
        "there, added together and divided equally among everyone who helped, "
        "rounded down. The recorded amounts match those printed values and "
        "that arithmetic.",
    )


def _unpaid(session: Session, settlement: Any, sheet_id: str) -> Answer:
    """A settlement that gave the character nothing."""
    agrees, shares = _settlement_agrees(session, settlement, sheet_id)
    mine = [s for s in shares if s.sheet_id == sheet_id]
    if (
        agrees is False
        or any(s.event_id is not None for s in mine)
        # A positive share named for the character but never credited.
        or (mine and settlement.share > 0)
    ):
        return ERROR
    return _cause(
        settlement,
        agrees,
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


def _xp(
    session: Session,
    story_id: UUID,
    number: int | None,
    when: Literal["latest", "first"] | None = None,
) -> Answer:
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
                # #231 M2 (A-43): the hero's awards, never a companion's.
                RpgSheetAdvancementORM.sheet_id == sheet_id,
                RpgSheetAdvancementORM.kind == "awarded",
            )
            .order_by(RpgSheetAdvancementORM.sequence)
        ).scalars()
    )
    settlements = {
        s.settlement_id: s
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
    for settlement in settlements.values():
        if settlement.turn_id not in paid_turns:
            candidates.append((settlement.recorded_at, 0, settlement))
    candidates.sort(key=lambda c: c[0])
    if not candidates:
        return NO_AWARD
    if number is None:
        # Never another award's verdict for an unnamed one ("where is my XP
        # for the wolf?" may name a fight with no award at all).
        return WHICH_AWARD
    candidates = [c for c in candidates if c[1] == number]
    if not candidates:
        return UNVERIFIED
    picked = candidates[-1 if when == "latest" else 0]
    if len(candidates) > 1 and (
        when is None or sum(c[0] == picked[0] for c in candidates) > 1
    ):
        # The same amount twice, and no timing that picks one: no verdict
        # until the Sojourner says which.
        return WHICH_AWARD
    found = picked[2]
    if not isinstance(found, tuple):
        return _unpaid(session, found, sheet_id)
    i, event = found
    answer = _award(session, event, events[i - 1] if i else None, settlements)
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
    # With the Sojourner's own Reaction, the total before it is theirs too.
    before = facts.total - facts.added if facts.total is not None else None
    if question.number not in (
        None,
        facts.total,
        before,
        *(facts.player_dice or ()),
    ):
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
    added = (
        f" with the {facts.added} the Reaction you chose to use added"
        if facts.added
        else ""
    )
    if facts.total is None:  # a roll the GameMaster made and showed you
        target = f" against DC {facts.dc}" if facts.dc is not None else ""
        return _public(
            f"That roll {result}{target}{added}; the records match it." + _LIMIT
        )
    if facts.added and facts.dc is not None:
        return _public(
            f"Your total of {facts.total - facts.added}{added} makes "
            f"{facts.total}, which against DC {facts.dc} {result}. Your dice, "
            "the modifiers you were shown and that Reaction make this total, and "
            f"that total against DC {facts.dc} gives this result." + _LIMIT
        )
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
    anomaly question. A failure to read the records raises: the caller
    makes it a pipeline error (:data:`UNAVAILABLE`), never a guess, a
    delivered Turn or the ordinary handler."""
    found = question(session, story_id, text)
    if found is None:
        return None
    return reply(session, story_id, found)
