"""CRD Issue 15d, Owner decision on anomaly questions: what an out-of-character
question about an unexpected outcome may be told, decided by code from the
story's own records and never from the question.

The RPG OOC handler (``docs/prompts/rpg_ooc_handler.md``) answers from the
block :func:`xp_outcomes` builds. Each checked outcome carries one verdict:

* ``public``: the records agree and nothing in the cause is hidden from the
  Sojourner; the handler explains it normally.
* ``intended_hidden``: the records agree, the outcome is the GameMaster's
  recorded act under the rules, and its cause involves something the
  Sojourner was never shown. The handler says it was intended and that
  explaining why would reveal story information the character does not know.
* ``error``: the records contradict each other or the sheet; the handler
  troubleshoots it as a platform error.
* ``no_record``: nothing here proves the outcome either way; the handler says
  so and never calls it intended.

Supported evidence paths, Experience Points only, all story-scoped:

* a challenge award: an ``awarded`` event (``rpg_sheet_advancements``,
  ``basis: challenge``);
* a creature's printed reward paid alone (C16, ``rpg_creature_rewards``,
  migration 0058);
* an encounter reward under #231 policy B (``rpg_xp_settlements``,
  ``rpg_xp_settlement_creatures``, ``rpg_xp_shares``, migration 0059): the
  pool of proven defeats, divided equally among the GameMaster's helpers and
  rounded down once;
* the sheet's total against the award ledger, and the story's most recently
  ended encounter (``rpg_turn_edges``) when no reward is recorded for it.

The block never names an id, a creature, a helper, the number of helpers, an
encounter's pool or the GameMaster's reason, so a right guess and a wrong one
read the same text. A share among helpers other than the character is
``intended_hidden``: no record proves the Sojourner was shown who the
GameMaster counted as helping (fails closed; see the 15d architecture note).
Reads only: nothing here writes.
"""

from __future__ import annotations

from typing import Any

import sqlalchemy as sa
from sqlalchemy.orm import Session

PUBLIC = "public"
HIDDEN = "intended_hidden"
ERROR = "error"
NO_RECORD = "no_record"

#: At most this many awards are listed, the latest last; the sheet total is
#: still checked against every one.
SHOWN = 5

_CHALLENGE = (
    "the GameMaster's award for a challenge overcome or an adventure "
    "completed; the rules leave its amount to the GameMaster"
)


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


def _award(session: Session, event: Any, settlement: Any | None) -> tuple[str, str]:
    """The verdict and player-safe basis of one ``awarded`` event."""
    from afterworlds.persistence.orm.dnd5e_state import RpgCreatureRewardORM

    p = event.payload or {}
    amount, before, after = (
        p.get("amount"),
        p.get("experience_points_before"),
        p.get("experience_points_after"),
    )
    if (
        not all(type(v) is int for v in (amount, before, after))
        or amount < 1
        or after != before + amount
        or p.get("decided") != "gamemaster"
    ):
        return ERROR, "this award's own record is inconsistent"
    if p.get("basis") == "challenge" and settlement is None:
        return PUBLIC, _CHALLENGE
    if p.get("basis") != "creatures":
        return NO_RECORD, "this award's kind is not one checked here"
    if p.get("amount_from") == "stat_block" and settlement is None:
        rewards = list(
            session.execute(
                sa.select(RpgCreatureRewardORM.experience_points).where(
                    RpgCreatureRewardORM.event_id == event.event_id
                )
            ).scalars()
        )
        if rewards != [amount]:
            return ERROR, "this creature reward disagrees with its record"
        return PUBLIC, (
            "the printed Experience Points of a creature your character was "
            "seen to defeat"
        )
    if p.get("amount_from") != "encounter_share" or settlement is None:
        return ERROR, "this encounter reward has no matching settlement record"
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
        return ERROR, "this encounter reward's records disagree"
    if len(shares) == 1:
        return PUBLIC, (
            "the printed Experience Points of the creatures your character "
            "defeated in that fight, all of them yours"
        )
    return HIDDEN, "an encounter reward, settled under the party-sharing rule"


def _unpaid(session: Session, settlement: Any, sheet_id: str) -> tuple[str, str]:
    """A settlement that moved nothing on the character's sheet."""
    agrees, shares = _settlement_agrees(session, settlement)
    mine = [s for s in shares if s.sheet_id == sheet_id]
    if not agrees or any(s.event_id is not None for s in mine):
        return ERROR, "this encounter reward's records disagree"
    return HIDDEN, (
        "an encounter reward settled under the party-sharing rule that gave "
        "your character no Experience Points"
    )


def xp_outcomes(session: Session, story_id: Any) -> str | None:
    """The OOC handler's ``Outcome Checks`` block for *story_id*, or ``None``
    when the story has no RPG character."""
    from afterworlds.persistence.crud.session_state import (
        get_rpg_session_state_by_story,
    )
    from afterworlds.persistence.orm.dnd5e_state import (
        RpgSheetAdvancementORM,
        RpgXpSettlementORM,
    )
    from afterworlds.pipeline.rpg.encounter_rewards import last_ended_encounter
    from afterworlds.services.dnd5e_state import service

    rpg = get_rpg_session_state_by_story(session, story_id)
    if rpg is None or rpg.character_sheet_id is None:
        return None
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
    settlements = list(
        session.execute(
            sa.select(RpgXpSettlementORM)
            .where(RpgXpSettlementORM.story_id == str(story_id))
            .order_by(RpgXpSettlementORM.recorded_at)
        ).scalars()
    )
    by_turn = {s.turn_id: s for s in settlements}

    lines: list[str] = []
    for event in events:
        verdict, basis = _award(session, event, by_turn.pop(event.turn_id, None))
        p = event.payload or {}
        lines.append(
            f"- XP award: +{p.get('amount')} (total {p.get('experience_points_before')}"
            f" -> {p.get('experience_points_after')}). Verdict: {verdict}. "
            f"Basis: {basis}."
        )
    for settlement in by_turn.values():
        verdict, basis = _unpaid(session, settlement, sheet_id)
        lines.append(f"- XP award: +0. Verdict: {verdict}. Basis: {basis}.")
    lines = lines[-SHOWN:]

    afters = [(e.payload or {}).get("experience_points_after") for e in events]
    befores = [(e.payload or {}).get("experience_points_before") for e in events]
    if events:
        # Read only once an award exists: a story still in setup has no sheet.
        xp = service.read_character(session, rpg.character_sheet_id).state
        if xp.experience_points != afters[-1] or befores[1:] != afters[:-1]:
            lines.append(
                f"- Sheet total: your sheet shows {xp.experience_points} XP, but "
                f"the recorded awards do not add up to it. Verdict: {ERROR}."
            )
        else:
            lines.append(
                f"- Sheet total: {xp.experience_points} XP, matching the "
                f"recorded awards. Verdict: {PUBLIC}."
            )
    elif not settlements:
        lines.append(
            "- No Experience Point award is recorded in this story. "
            f"Verdict: {NO_RECORD}."
        )

    ended = last_ended_encounter(session, story_id)
    if ended is not None and str(ended[0]) not in {s.encounter_id for s in settlements}:
        lines.append(
            "- The most recently ended fight has no Experience Point reward "
            f"recorded yet. Verdict: {NO_RECORD}."
        )
    return "\n".join(
        [
            "## Outcome Checks",
            "Checked by code against this story's records. Supported: "
            "Experience Point awards and the sheet's total only.",
            *lines,
        ]
    )
