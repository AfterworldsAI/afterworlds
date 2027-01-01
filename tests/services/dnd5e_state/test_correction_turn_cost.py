"""CRD Issue 15d, Owner decision of 2026-12-08 -- Afterworlds pays for the
hosted Turn that only verifies a held sheet correction.

The turn route's own worker flow (``_submit_turn_sync``: access selection,
the real orchestrator and adjudication pass, settlement) runs on a real
database with a held correction made through the player's seam; only the
provider is scripted. What is proved: a settled or a deferred correction
Turn is not charged and its cost is recorded as waived, with credits or
without; an exhausted balance alone does not block it; nothing the client
sends can waive or admit an ordinary Turn; a waiver-admitted Turn that would
do anything else is not delivered and costs the player nothing; no
subscription, an inactive one, and BYOK keep their own rules; and the
ledger replays to the same balances. The play view's explicit correction
request is ruled on at any balance without classifying its text, and is
refused before any work when no correction is held.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import OperationalError

from afterworlds.api.dto import MovePathDTO, TurnSubmissionResponse
from afterworlds.api.errors import ApiErrorCode, ApiErrorResponse
from afterworlds.api.routes import turns
from afterworlds.api.routes.turns import _submit_turn_sync
from afterworlds.entitlement.enums import (
    EntitlementEventType,
    HostedAccessDeactivationReason,
    HostedAccessPlan,
    RuntimeAccessPath,
)
from afterworlds.entitlement.errors import EntitlementSettlementConflictError
from afterworlds.entitlement.orm import EntitlementEvent
from afterworlds.entitlement.payloads import (
    ByokLicenseActivatedPayload,
    HostedAccessActivatedPayload,
    HostedAccessDeactivatedPayload,
    SubscriptionCreditGrantPayload,
)
from afterworlds.entitlement.policy import TurnCostPolicy
from afterworlds.entitlement.replay import rebuild_entitlement_state
from afterworlds.entitlement.service import EntitlementService
from afterworlds.models.enums import IntentType, RpgPlayStatus
from afterworlds.persistence.crud.session_state import (
    get_rpg_session_state_by_story,
    update_rpg_session_state,
)
from afterworlds.persistence.orm.dnd5e_state import RpgSheetAdvancementORM
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.provider._models import ProviderToolCallPart
from tests.services.dnd5e_state.conftest import Table
from tests.services.dnd5e_state.test_sheet_correction_turn import (
    OLD,
    SOJOURNER,
    GameMaster,
    Rig,
    Seeder,
    answer,
    held_story,
    rig,
)
from tests.services.dnd5e_state.test_sheet_repair import (
    corrections,
    in_story,
    reloaded,
    waiting,
)

T0 = datetime(2026, 12, 8, tzinfo=UTC)
#: The text the play view sends for a correction Turn. A label, not a key.
PAUSE = "I pause for a moment."


class Byok:
    def __init__(self, ready: bool) -> None:
        self.ready = ready

    def is_byok_runnable(self, sojourner_id: UUID) -> bool:
        return self.ready


def account(
    table: Table,
    credits: str | None,
    *,
    active: bool = True,
    byok: bool = False,
) -> None:
    """The Sojourner's entitlement, through the one approved mutation path.
    ``credits=None`` means no hosted subscription at all."""
    with table.factory() as s:
        svc = EntitlementService(s)
        if credits is not None:
            svc.receive_entitlement_event(
                SOJOURNER,
                EntitlementEventType.HOSTED_ACCESS_ACTIVATED,
                HostedAccessActivatedPayload(
                    plan=HostedAccessPlan.SUBSCRIPTION, effective_at=T0
                ),
            )
            if Decimal(credits) > 0:
                svc.receive_entitlement_event(
                    SOJOURNER,
                    EntitlementEventType.SUBSCRIPTION_CREDIT_GRANT,
                    SubscriptionCreditGrantPayload(hosted_credit_delta=credits),
                )
            if not active:
                svc.receive_entitlement_event(
                    SOJOURNER,
                    EntitlementEventType.HOSTED_ACCESS_DEACTIVATED,
                    HostedAccessDeactivatedPayload(
                        effective_at=T0,
                        reason=HostedAccessDeactivationReason.PAYMENT_FAILED,
                    ),
                )
        if byok:
            svc.receive_entitlement_event(
                SOJOURNER,
                EntitlementEventType.BYOK_LICENSE_ACTIVATED,
                ByokLicenseActivatedPayload(purchased_at=T0),
            )


def ledger(table: Table) -> list[EntitlementEvent]:
    with table.factory() as s:
        return list(
            s.scalars(
                sa.select(EntitlementEvent)
                .where(EntitlementEvent.sojourner_id == SOJOURNER)
                .order_by(EntitlementEvent.global_sequence)
            )
        )


def turn_events(table: Table) -> list[tuple[str, UUID | None]]:
    """The Turn-linked entitlement events: deductions and waivers."""
    return [(e.event_type, e.turn_id) for e in ledger(table) if e.turn_id is not None]


def balance(table: Table) -> Decimal | None:
    with table.factory() as s:
        status = EntitlementService(s).get_access_path_status(SOJOURNER)
    return status.total_hosted_credit_balance


def submit(
    table: Table,
    r: Rig,
    text: str = PAUSE,
    *,
    byok_ready: bool = False,
    move_path: MovePathDTO | None = None,
) -> TurnSubmissionResponse:
    """POST /turns's worker flow, under the rig's real orchestrator."""
    return _submit_turn_sync(
        table.factory,
        r.orch,
        Byok(byok_ready),  # type: ignore[arg-type]
        r.story,
        SOJOURNER,
        text,
        move_path,
    )


def playing_story(table: Table, srd_content: Seeder) -> UUID:
    """An in-play story with no correction waiting."""
    story, _ = in_story(table, srd_content, OLD)
    with table.factory() as s, s.begin():
        state = get_rpg_session_state_by_story(s, story)
        assert state is not None
        update_rpg_session_state(
            s, state.model_copy(update={"play_status": RpgPlayStatus.IN_PLAY})
        )
    return story


ORDINARY = ProviderToolCallPart(
    tool_name="produce_adjudication_proposals", tool_input={"rolls": []}
)


@pytest.mark.parametrize("credits", ["50", "0"], ids=["with_credits", "zero"])
@pytest.mark.parametrize(
    ("timing", "kind"),
    [("expired", "settled"), ("unresolved", "deferred")],
    ids=["settled", "deferred"],
)
def test_a_correction_turn_is_not_charged_and_its_cost_is_recorded(
    table: Table, srd_content: Seeder, credits: str, timing: str, kind: str
) -> None:
    story, _ = held_story(table, srd_content, OLD)
    account(table, credits)
    r = rig(table, story, GameMaster([answer(timing)]))
    try:
        response = submit(table, r)
    finally:
        r.orch.close()
    assert (
        response.disposition is PipelineDisposition.DELIVERED
    ), response.pipeline_error_summary
    assert response.settlement_warning is None
    assert balance(table) == Decimal(credits)
    assert corrections(table, story)[-1][:3] == (kind, 1, str(response.turn_id))
    [waived] = [e for e in ledger(table) if e.turn_id is not None]
    assert (waived.event_type, waived.turn_id) == (
        EntitlementEventType.HOSTED_TURN_COST_WAIVED.value,
        response.turn_id,
    )
    payload = json.loads(waived.payload_json)
    assert payload["reason"] == f"sheet_correction_{kind}"
    assert Decimal(payload["waived_credits"]) > 0  # the cost Afterworlds covered


def test_the_hold_continues_to_admit_until_the_correction_is_ruled_on(
    table: Table, srd_content: Seeder
) -> None:
    """A failed correction Turn writes nothing, costs nothing, and the same
    waiver admits the retry; the hold, not the client, decides."""
    story, _ = held_story(table, srd_content, OLD)
    account(table, "0")
    r = rig(table, story, GameMaster(fails=RuntimeError("provider down")))
    try:
        failed = submit(table, r)
        assert failed.disposition is PipelineDisposition.PIPELINE_ERROR
        assert waiting(table, story) is not None
        assert turn_events(table) == []
        r.gamemaster.fails = None
        r.gamemaster.parts = [answer("active_later_round")]
        assert submit(table, r).disposition is PipelineDisposition.DELIVERED
        # Ruled on: the next Turn at zero balance is ordinary, and blocked.
        with pytest.raises(ApiErrorResponse) as blocked:
            submit(table, r)
    finally:
        r.orch.close()
    assert blocked.value.error.error_code is ApiErrorCode.ENTITLEMENT_BLOCKED
    assert [t for t, _ in turn_events(table)] == ["hosted_turn_cost_waived"]
    assert balance(table) == 0


def test_an_ordinary_turn_is_charged_whatever_the_client_sends(
    table: Table, srd_content: Seeder
) -> None:
    """The play view's correction text on a story with no hold is ordinary."""
    story = playing_story(table, srd_content)
    account(table, "50")
    r = rig(table, story, GameMaster([ORDINARY]))
    try:
        response = submit(table, r)
    finally:
        r.orch.close()
    assert response.disposition is PipelineDisposition.DELIVERED
    assert [t for t, _ in turn_events(table)] == ["credit_deduction"]
    left = balance(table)
    assert left is not None and left < 50


def test_zero_balance_with_no_hold_blocks_before_any_provider_call(
    table: Table, srd_content: Seeder
) -> None:
    story = playing_story(table, srd_content)
    account(table, "0")
    r = rig(table, story, GameMaster([ORDINARY]))
    try:
        with pytest.raises(ApiErrorResponse) as blocked:
            submit(table, r)
    finally:
        r.orch.close()
    assert blocked.value.error.error_code is ApiErrorCode.ENTITLEMENT_BLOCKED
    assert r.gamemaster.requests == [] and r.writer.calls == []


def test_a_hold_does_not_admit_a_move_at_zero_balance(
    table: Table, srd_content: Seeder
) -> None:
    story, _ = held_story(table, srd_content, OLD)
    account(table, "0")
    r = rig(table, story, GameMaster([answer("expired")]))
    try:
        with pytest.raises(ApiErrorResponse) as blocked:
            submit(table, r, move_path=MovePathDTO(squares=["A1", "A2"]))
    finally:
        r.orch.close()
    assert blocked.value.error.error_code is ApiErrorCode.ENTITLEMENT_BLOCKED
    assert r.gamemaster.requests == [] and waiting(table, story) is not None


def test_a_waiver_admitted_turn_that_would_do_something_else_is_not_delivered(
    table: Table, srd_content: Seeder
) -> None:
    """An out-of-character request at zero balance with a real hold: the
    Turn is not delivered, nothing is written or charged, the hold stays."""
    story, sheet = held_story(table, srd_content, OLD)
    account(table, "0")
    r = rig(table, story, GameMaster([answer("expired")]), intent=IntentType.OOC)
    try:
        response = submit(table, r, "What are the rules for grappling?")
    finally:
        r.orch.close()
    assert response.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "only to settle the sheet correction" in (
        response.pipeline_error_summary or ""
    )
    assert r.gamemaster.requests == [] and r.writer.calls == []
    assert reloaded(table, sheet) == (1, OLD) and waiting(table, story) is not None
    assert turn_events(table) == [] and balance(table) == 0


def advancement_log(table: Table, story: UUID) -> list[str]:
    with table.factory() as s:
        return list(
            s.scalars(
                sa.select(RpgSheetAdvancementORM.kind).where(
                    RpgSheetAdvancementORM.story_id == str(story)
                )
            )
        )


AWARD = {"basis": "challenge", "amount": 300, "reason": "settled the correction"}


@pytest.mark.parametrize(
    ("part", "delivered"),
    [
        (answer("expired"), True),
        (answer("unresolved"), True),
        (answer("expired", experience_award=AWARD), False),
    ],
    ids=["settled", "deferred", "award_attempted"],
)
def test_a_correction_only_turn_never_awards_experience(
    table: Table, srd_content: Seeder, part: ProviderToolCallPart, delivered: bool
) -> None:
    """A waiver-admitted Turn is the correction's own: ``settle_correction``
    asks only ``determine_reduction``, whose result has no award, and one
    smuggled into the answer is an unusable ruling, so the Turn writes
    nothing, charges nothing and the hold stays."""
    story, sheet = held_story(table, srd_content, OLD)
    account(table, "0")
    r = rig(table, story, GameMaster([part]))
    try:
        response = submit(table, r)
    finally:
        r.orch.close()
    assert (
        response.disposition is PipelineDisposition.DELIVERED
    ) is delivered, response.pipeline_error_summary
    assert advancement_log(table, story) == []
    assert reloaded(table, sheet)[1].experience_points == OLD.experience_points
    assert balance(table) == 0
    if not delivered:
        assert turn_events(table) == [] and waiting(table, story) is not None


def test_with_credits_an_ooc_turn_beside_a_hold_is_charged(
    table: Table, srd_content: Seeder
) -> None:
    story, _ = held_story(table, srd_content, OLD)
    account(table, "50")
    r = rig(table, story, GameMaster([answer("expired")]), intent=IntentType.OOC)
    try:
        response = submit(table, r, "What are the rules for grappling?")
    finally:
        r.orch.close()
    assert (
        response.disposition is PipelineDisposition.OOC_HANDLED
    ), response.pipeline_error_summary
    assert [t for t, _ in turn_events(table)] == ["credit_deduction"]
    assert waiting(table, story) is not None


def test_the_orchestrator_refuses_a_correction_only_turn_with_nothing_held(
    table: Table, srd_content: Seeder
) -> None:
    """The second rail: a waiver-admitted Turn whose story no longer holds a
    correction is ordinary adjudication, so it is not delivered."""
    story = playing_story(table, srd_content)
    r = rig(table, story, GameMaster([ORDINARY]))
    try:
        result = r.orch.orchestrate_turn(
            r.story,
            r.node,
            PAUSE,
            SOJOURNER,
            RuntimeAccessPath.HOSTED,
            correction_only=True,
        )
    finally:
        r.orch.close()
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    assert r.gamemaster.requests == [] and r.writer.calls == []


def test_a_hold_gone_before_adjudication_never_asks_the_ordinary_gamemaster(
    table: Table, srd_content: Seeder
) -> None:
    """Admitted at zero balance for a real hold that a concurrent Turn rules
    on before this Turn's adjudication reads it: no GameMaster request."""
    story, sheet = held_story(table, srd_content, OLD)
    account(table, "0")
    r = rig(table, story, GameMaster([ORDINARY]))
    r.orch._rpg_correction_loader = lambda _story_id: None  # the hold, gone
    try:
        response = submit(table, r)
    finally:
        r.orch.close()
    assert response.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "only to settle the sheet correction" in (
        response.pipeline_error_summary or ""
    )
    assert r.gamemaster.requests == [] and r.writer.calls == []
    assert reloaded(table, sheet) == (1, OLD)
    assert turn_events(table) == [] and balance(table) == 0


def test_an_unreadable_ruling_keeps_the_turn_and_charges_nothing(
    table: Table, srd_content: Seeder, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The ruling read fails after delivery: the Turn stays delivered, no
    cost is settled either way, and the durable settlement anomaly is made."""
    story, _ = held_story(table, srd_content, OLD)
    account(table, "50")

    def unreadable(*_: object) -> None:
        raise OperationalError("SELECT", {}, Exception("database is locked"))

    recorded: list[dict[str, object]] = []
    monkeypatch.setattr(turns.rpg_sheet, "turn_ruling", unreadable)
    monkeypatch.setattr(
        turns, "record_settlement_failure", lambda _sink, **kw: recorded.append(kw)
    )
    r = rig(table, story, GameMaster([answer("expired")]))
    try:
        response = submit(table, r)
    finally:
        r.orch.close()
    assert (
        response.disposition is PipelineDisposition.DELIVERED
    ), response.pipeline_error_summary
    assert response.settlement_warning
    assert corrections(table, story)[-1][:3] == ("settled", 1, str(response.turn_id))
    assert turn_events(table) == [] and balance(table) == Decimal("50")
    [anomaly] = recorded
    assert anomaly["turn_id"] == str(response.turn_id)
    assert anomaly["error_class"] == "EntitlementSettlementError"


@pytest.mark.parametrize(
    ("credits", "active"),
    [(None, True), ("0", False)],
    ids=["no_subscription", "inactive_subscription"],
)
def test_a_hold_does_not_admit_without_an_active_subscription(
    table: Table, srd_content: Seeder, credits: str | None, active: bool
) -> None:
    story, _ = held_story(table, srd_content, OLD)
    account(table, credits, active=active)
    r = rig(table, story, GameMaster([answer("expired")]))
    try:
        with pytest.raises(ApiErrorResponse) as blocked:
            submit(table, r)
    finally:
        r.orch.close()
    assert blocked.value.error.error_code is ApiErrorCode.ENTITLEMENT_BLOCKED
    assert r.gamemaster.requests == []


def test_byok_keeps_precedence_and_records_no_hosted_cost(
    table: Table, srd_content: Seeder
) -> None:
    story, _ = held_story(table, srd_content, OLD)
    account(table, "0", byok=True)
    r = rig(table, story, GameMaster([answer("expired")]))
    try:
        response = submit(table, r, byok_ready=True)
    finally:
        r.orch.close()
    assert response.disposition is PipelineDisposition.DELIVERED
    assert corrections(table, story)[-1][0] == "settled"
    assert turn_events(table) == []


def test_a_waived_turn_is_recorded_once_never_charged_and_replays(
    table: Table, srd_content: Seeder
) -> None:
    story, _ = held_story(table, srd_content, OLD)
    account(table, "50")
    r = rig(table, story, GameMaster([answer("expired")]))
    try:
        result = r.turn()
    finally:
        r.orch.close()
    assert result.disposition is PipelineDisposition.DELIVERED
    reason = "sheet_correction_settled"
    with table.factory() as s:
        svc = EntitlementService(s)
        first = svc.waive_hosted_turn_cost(
            SOJOURNER, result, policy=TurnCostPolicy(), reason=reason
        )
        again = svc.waive_hosted_turn_cost(
            SOJOURNER, result, policy=TurnCostPolicy(), reason=reason
        )
        assert again.event_id == first.event_id
        with pytest.raises(EntitlementSettlementConflictError):
            svc.settle_hosted_turn_cost(
                SOJOURNER,
                result,
                policy=TurnCostPolicy(),
                access_path=RuntimeAccessPath.HOSTED,
            )
    events = ledger(table)
    replayed = rebuild_entitlement_state(SOJOURNER, events)
    assert replayed.hosted_credit_balance == Decimal("50")
    assert replayed.top_up_credit_balance == 0
    assert [e.event_type for e in events].count("hosted_turn_cost_waived") == 1


def test_a_charged_turn_cannot_then_be_waived(
    table: Table, srd_content: Seeder
) -> None:
    story = playing_story(table, srd_content)
    account(table, "50")
    r = rig(table, story, GameMaster([ORDINARY]))
    try:
        result = r.turn()
    finally:
        r.orch.close()
    with table.factory() as s:
        svc = EntitlementService(s)
        svc.settle_hosted_turn_cost(
            SOJOURNER,
            result,
            policy=TurnCostPolicy(),
            access_path=RuntimeAccessPath.HOSTED,
        )
        with pytest.raises(EntitlementSettlementConflictError):
            svc.waive_hosted_turn_cost(
                SOJOURNER,
                result,
                policy=TurnCostPolicy(),
                reason="sheet_correction_settled",
            )


# --- The play view's explicit correction request (``sheet_correction``) ---


#: The client's words; distinctive, so finding it anywhere means it leaked
#: (a plain "ogre" also matches the prompt's "progress").
CLIENT_TEXT = "I attack the Zyxquorbel sentinel."


def request_correction(
    table: Table, r: Rig, text: str = CLIENT_TEXT
) -> TurnSubmissionResponse:
    """The button's request; the client's words are not the Turn's."""
    return _submit_turn_sync(
        table.factory,
        r.orch,
        Byok(False),  # type: ignore[arg-type]
        r.story,
        SOJOURNER,
        text,
        sheet_correction=True,
    )


@pytest.mark.parametrize("credits", ["50", "0"], ids=["with_credits", "zero"])
def test_a_requested_correction_is_ruled_on_without_classifying_its_text(
    table: Table, srd_content: Seeder, credits: str
) -> None:
    """At any balance, with a classifier that would call it OOC: the Turn
    has a fixed in-character intent and the server's words, and is waived."""
    story, _ = held_story(table, srd_content, OLD)
    account(table, credits)
    r = rig(table, story, GameMaster([answer("expired")]), intent=IntentType.OOC)
    try:
        response = request_correction(table, r)
    finally:
        r.orch.close()
    assert (
        response.disposition is PipelineDisposition.DELIVERED
    ), response.pipeline_error_summary
    assert r.orch._intent_classifier.calls == []  # type: ignore[attr-defined]
    assert "Zyxquorbel" not in repr(r.writer.calls) + repr(r.gamemaster.requests)
    assert corrections(table, story)[-1][:3] == ("settled", 1, str(response.turn_id))
    assert turn_events(table) == [
        (EntitlementEventType.HOSTED_TURN_COST_WAIVED.value, response.turn_id)
    ]
    assert balance(table) == Decimal(credits)


@pytest.mark.parametrize(
    "credits", ["50", "0"], ids=["stale_paid_click", "zero_balance_misuse"]
)
def test_a_correction_request_without_a_hold_fails_before_any_work(
    table: Table, srd_content: Seeder, credits: str
) -> None:
    """A stale second click after the hold settled, or a request with no hold
    at all: typed refusal, no provider call, no Turn, nothing charged or
    waived, whatever the balance."""
    story = playing_story(table, srd_content)
    account(table, credits)
    r = rig(table, story, GameMaster([ORDINARY]))
    try:
        with pytest.raises(ApiErrorResponse) as refused:
            request_correction(table, r)
    finally:
        r.orch.close()
    assert refused.value.status_code == 409
    assert refused.value.error.error_code is ApiErrorCode.SHEET_CORRECTION_NOT_HELD
    assert r.orch._intent_classifier.calls == []  # type: ignore[attr-defined]
    assert r.gamemaster.requests == [] and r.writer.calls == []
    assert turn_events(table) == [] and balance(table) == Decimal(credits)


def test_a_correction_request_takes_no_move(table: Table, srd_content: Seeder) -> None:
    story, _ = held_story(table, srd_content, OLD)
    account(table, "50")
    r = rig(table, story, GameMaster([answer("expired")]))
    try:
        with pytest.raises(ApiErrorResponse) as refused:
            _submit_turn_sync(
                table.factory,
                r.orch,
                Byok(False),  # type: ignore[arg-type]
                r.story,
                SOJOURNER,
                PAUSE,
                MovePathDTO(squares=["A1", "A2"]),
                sheet_correction=True,
            )
    finally:
        r.orch.close()
    assert refused.value.error.error_code is ApiErrorCode.VALIDATION_FAILED
    assert r.gamemaster.requests == [] and waiting(table, story) is not None
