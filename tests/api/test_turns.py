"""Turn submission: entitlement gating, disposition envelope, and the
Binding Decision 8 per-story lock.

The real orchestrator makes real provider calls, so these tests inject a
stub via ``app.dependency_overrides[get_orchestrator]`` -- exactly the
seam ``api/deps.py::get_orchestrator`` exists for.
"""

from __future__ import annotations

import contextlib
import threading
import time
from uuid import UUID, uuid4

import pytest

from afterworlds.api.deps import get_orchestrator
from afterworlds.entitlement.errors import (
    EntitlementConcurrencyError,
    EntitlementIdempotencyConflictError,
    EntitlementSettlementConflictError,
    EntitlementSettlementError,
)
from afterworlds.entitlement.service import EntitlementService
from tests.api._fixtures import (
    make_delivered_result,
    make_pipeline_error_result,
    make_refused_by_provider_result,
)
from tests.entitlement.conftest import (
    activate_byok,
    activate_hosted,
    grant_subscription_credits,
)


class _StubOrchestrator:
    def __init__(self, result_factory, *, delay: float = 0.0, barrier=None):
        self._result_factory = result_factory
        self._delay = delay
        # Rendezvous seam: with a barrier, every call waits for its partner
        # inside orchestrate_turn, so "did two turns actually run at the same
        # time?" is answered by whether they met -- not by wall-clock
        # arithmetic over the whole request pair.
        self._barrier = barrier
        self.calls: list[tuple] = []
        self.overlapped: bool | None = None

    def orchestrate_turn(
        self, story_id, node_id, user_input, sojourner_id, access_path, **kw
    ):
        self.calls.append((story_id, node_id, user_input, sojourner_id, access_path))
        if self._barrier is not None:
            try:
                self._barrier.wait()
                self.overlapped = True
            except threading.BrokenBarrierError:
                # Serialized execution: the first caller waited out the
                # barrier timeout alone, which breaks the barrier for every
                # later caller too. Record it and return a normal result --
                # the test asserts on this flag, and an exception escaping
                # the stub would be indistinguishable from a route defect.
                self.overlapped = False
        if self._delay:
            time.sleep(self._delay)
        return self._result_factory()


def _create_story(client) -> str:  # type: ignore[no-untyped-def]
    resp = client.post("/api/stories", json={"title": "T", "mode": "branching"})
    assert resp.status_code == 201, resp.text
    return resp.json()["story_id"]  # type: ignore[no-any-return]


def _seed_hosted(client) -> None:  # type: ignore[no-untyped-def]
    session = client.app.state.session_factory()
    try:
        service = EntitlementService(session)
        sojourner_id = client.app.state.sojourner_id
        activate_hosted(service, sojourner_id)
        grant_subscription_credits(service, sojourner_id)
        session.commit()
    finally:
        session.close()


def _seed_byok(client) -> None:  # type: ignore[no-untyped-def]
    session = client.app.state.session_factory()
    try:
        service = EntitlementService(session)
        activate_byok(service, client.app.state.sojourner_id)
        session.commit()
    finally:
        session.close()


def test_turn_submission_rejects_client_supplied_writing_provenance(
    client,  # type: ignore[no-untyped-def]
) -> None:
    """Regression (PR #126 review round 5, owner decision): Writing turn
    provenance is server-derived only. ``TurnSubmissionRequest`` has no
    ``work_product_kind``/``canon_eligibility_override`` fields, so
    ``extra="forbid"`` must reject any client attempt to supply them --
    this must never be re-opened as a client-supplied trust boundary."""
    story_id = _create_story(client)
    resp = client.post(
        f"/api/stories/{story_id}/turns",
        json={
            "user_input": "hello",
            "work_product_kind": "prose_continuation",
            "canon_eligibility_override": "extractor_eligible",
        },
    )
    assert resp.status_code == 422
    assert resp.json()["error_code"] == "validation_failed"


@pytest.mark.parametrize("seed_credits", [True, False], ids=["credits", "none"])
def test_a_sheet_correction_request_without_a_hold_is_refused_over_http(
    client, seed_credits: bool  # type: ignore[no-untyped-def]
) -> None:
    """CRD Issue 15d: the client's ``sheet_correction`` flag is a request, not
    a key. With no correction held it is refused before access selection and
    the orchestrator, and nothing is charged or waived."""
    story_id = _create_story(client)
    if seed_credits:
        _seed_hosted(client)
    stub = _StubOrchestrator(make_delivered_result)
    client.app.dependency_overrides[get_orchestrator] = lambda: stub

    resp = client.post(
        f"/api/stories/{story_id}/turns",
        json={"user_input": "I attack.", "sheet_correction": True},
    )
    assert resp.status_code == 409, resp.text
    assert resp.json()["error_code"] == "sheet_correction_not_held"
    assert stub.calls == []
    from afterworlds.entitlement.orm import EntitlementEvent

    session = client.app.state.session_factory()
    try:
        linked = session.query(EntitlementEvent).filter(
            EntitlementEvent.turn_id.is_not(None)
        )
        assert linked.count() == 0
    finally:
        session.close()


def test_a_sheet_correction_flag_must_be_a_boolean(client) -> None:  # type: ignore[no-untyped-def]
    story_id = _create_story(client)
    resp = client.post(
        f"/api/stories/{story_id}/turns",
        json={"user_input": "hello", "sheet_correction": "yes"},
    )
    assert resp.status_code == 422
    assert resp.json()["error_code"] == "validation_failed"


def test_no_entitlement_blocks_before_orchestrator_call(client) -> None:  # type: ignore[no-untyped-def]
    story_id = _create_story(client)
    stub = _StubOrchestrator(make_pipeline_error_result)
    client.app.dependency_overrides[get_orchestrator] = lambda: stub

    resp = client.post(f"/api/stories/{story_id}/turns", json={"user_input": "hello"})
    assert resp.status_code == 403
    assert resp.json()["error_code"] == "entitlement_blocked"
    assert stub.calls == []


def test_byok_licensed_without_credentials_blocks(client) -> None:  # type: ignore[no-untyped-def]
    story_id = _create_story(client)
    _seed_byok(client)
    stub = _StubOrchestrator(make_pipeline_error_result)
    client.app.dependency_overrides[get_orchestrator] = lambda: stub

    resp = client.post(f"/api/stories/{story_id}/turns", json={"user_input": "hello"})
    assert resp.status_code == 403
    assert resp.json()["error_code"] == "byok_credentials_required"
    assert stub.calls == []


def test_delivered_turn_settles_hosted_cost(client) -> None:  # type: ignore[no-untyped-def]
    story_id = _create_story(client)
    _seed_hosted(client)
    turn_id = uuid4()
    stub = _StubOrchestrator(lambda: make_delivered_result(turn_id))
    client.app.dependency_overrides[get_orchestrator] = lambda: stub

    resp = client.post(f"/api/stories/{story_id}/turns", json={"user_input": "hello"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["disposition"] == "delivered"
    assert body["turn_id"] == str(turn_id)
    assert body["settlement_warning"] is None
    assert len(stub.calls) == 1
    assert stub.calls[0][4].value == "hosted"

    # Settlement actually ran: a CREDIT_DEDUCTION event exists for this turn.
    from afterworlds.entitlement.orm import EntitlementEvent

    session = client.app.state.session_factory()
    try:
        events = (
            session.query(EntitlementEvent)
            .filter(EntitlementEvent.turn_id == turn_id)
            .all()
        )
        assert len(events) == 1
    finally:
        session.close()


def test_settlement_failure_survives_turn_and_surfaces_warning(client) -> None:  # type: ignore[no-untyped-def]
    """Binding Decision 5 / DoR-D: settlement failure never rolls back or
    hides the delivered turn -- it's a non-blocking warning field."""
    story_id = _create_story(client)
    _seed_hosted(client)
    turn_id = uuid4()
    stub = _StubOrchestrator(
        lambda: make_delivered_result(turn_id, with_usage_metrics=False)
    )
    client.app.dependency_overrides[get_orchestrator] = lambda: stub

    resp = client.post(f"/api/stories/{story_id}/turns", json={"user_input": "hello"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["disposition"] == "delivered"
    assert body["turn_id"] == str(turn_id)
    assert body["settlement_warning"] is not None

    from afterworlds.entitlement.orm import EntitlementEvent

    session = client.app.state.session_factory()
    try:
        events = (
            session.query(EntitlementEvent)
            .filter(EntitlementEvent.turn_id == turn_id)
            .all()
        )
        # No acknowledgement/deduction row created on settlement failure.
        assert events == []
    finally:
        session.close()


@pytest.mark.parametrize(
    "error_class",
    [
        EntitlementSettlementError,
        EntitlementSettlementConflictError,
        EntitlementIdempotencyConflictError,
        EntitlementConcurrencyError,
    ],
)
def test_each_settlement_write_failure_survives_turn(
    client,  # type: ignore[no-untyped-def]
    monkeypatch,  # type: ignore[no-untyped-def]
    error_class,  # type: ignore[no-untyped-def]
) -> None:
    """Round 6 P2: settle_hosted_turn_cost() can raise any of four
    settlement write failures, not just EntitlementSettlementError -- all
    four must preserve the delivered turn and surface settlement_warning
    (Binding Decision 5 / DoR-D). Logging is asserted by spying on the
    route module's logger directly rather than via caplog, since
    TestClient dispatches the handler on a worker thread and caplog's
    handler attachment is not reliably observed across that boundary."""
    from afterworlds.api.routes import turns as turns_module

    def _raise(*args, **kwargs):  # type: ignore[no-untyped-def]
        raise error_class("forced for test")

    monkeypatch.setattr(EntitlementService, "settle_hosted_turn_cost", _raise)

    logged: list[tuple] = []
    original_error = turns_module.logger.error

    def _spy_error(*args, **kwargs):  # type: ignore[no-untyped-def]
        logged.append((args, kwargs))
        return original_error(*args, **kwargs)

    monkeypatch.setattr(turns_module.logger, "error", _spy_error)

    story_id = _create_story(client)
    _seed_hosted(client)
    turn_id = uuid4()
    stub = _StubOrchestrator(lambda: make_delivered_result(turn_id))
    client.app.dependency_overrides[get_orchestrator] = lambda: stub

    resp = client.post(f"/api/stories/{story_id}/turns", json={"user_input": "hello"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["disposition"] == "delivered"
    assert body["turn_id"] == str(turn_id)
    assert body["settlement_warning"] is not None
    assert len(logged) == 1
    _, kwargs = logged[0]
    assert kwargs["extra"]["error_class"] == error_class.__name__


def test_non_settlement_exception_still_surfaces_as_internal_error(
    client,  # type: ignore[no-untyped-def]
    monkeypatch,  # type: ignore[no-untyped-def]
) -> None:
    """Only the four named settlement write failures are caught -- an
    unrelated exception from settle_hosted_turn_cost() must still surface
    as an internal error, not be silently absorbed into a warning.

    Uses a second TestClient (raise_server_exceptions=False) on the same
    app: the default client re-raises unhandled exceptions instead of
    returning app.py's registered Exception handler's 500 response, since
    Starlette's ServerErrorMiddleware re-raises after building that
    response so ASGI servers/test clients can still observe it."""
    from fastapi.testclient import TestClient

    def _raise(*args, **kwargs):  # type: ignore[no-untyped-def]
        raise RuntimeError("unrelated failure")

    monkeypatch.setattr(EntitlementService, "settle_hosted_turn_cost", _raise)

    story_id = _create_story(client)
    _seed_hosted(client)
    stub = _StubOrchestrator(lambda: make_delivered_result(uuid4()))
    client.app.dependency_overrides[get_orchestrator] = lambda: stub

    lenient_client = TestClient(client.app, raise_server_exceptions=False)
    resp = lenient_client.post(
        f"/api/stories/{story_id}/turns", json={"user_input": "hello"}
    )
    assert resp.status_code == 500


def test_delivered_turn_envelope_carries_refreshed_visible_state(client) -> None:  # type: ignore[no-untyped-def]
    story_id = _create_story(client)
    _seed_hosted(client)
    client.post(
        f"/api/stories/{story_id}/setup",
        json={
            "mode": "branching",
            "interaction_style": "freeform_only",
            "branching_cadence": "balanced",
        },
    )
    stub = _StubOrchestrator(make_delivered_result)
    client.app.dependency_overrides[get_orchestrator] = lambda: stub

    resp = client.post(f"/api/stories/{story_id}/turns", json={"user_input": "hello"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["visible_state"]["interaction_style"] == "freeform_only"


def test_pipeline_error_result_returns_200_with_envelope(client) -> None:  # type: ignore[no-untyped-def]
    story_id = _create_story(client)
    _seed_hosted(client)
    stub = _StubOrchestrator(lambda: make_pipeline_error_result("boom"))
    client.app.dependency_overrides[get_orchestrator] = lambda: stub

    resp = client.post(f"/api/stories/{story_id}/turns", json={"user_input": "hello"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["disposition"] == "pipeline_error"
    assert body["pipeline_error_summary"] == "boom"
    assert body["turn_id"] is None


def test_extra_field_in_request_rejected(client) -> None:  # type: ignore[no-untyped-def]
    story_id = _create_story(client)
    resp = client.post(
        f"/api/stories/{story_id}/turns",
        json={"user_input": "hello", "access_path": "byok"},
    )
    assert resp.status_code == 422


def test_missing_story_returns_404(client) -> None:  # type: ignore[no-untyped-def]
    resp = client.post(f"/api/stories/{uuid4()}/turns", json={"user_input": "hi"})
    assert resp.status_code == 404


def test_concurrent_submissions_same_story_one_call_one_409(client) -> None:  # type: ignore[no-untyped-def]
    story_id = _create_story(client)
    _seed_hosted(client)
    stub = _StubOrchestrator(make_delivered_result, delay=0.3)
    client.app.dependency_overrides[get_orchestrator] = lambda: stub

    results: list[int] = []

    def _fire() -> None:
        r = client.post(f"/api/stories/{story_id}/turns", json={"user_input": "x"})
        results.append(r.status_code)

    t1 = threading.Thread(target=_fire)
    t1.start()
    time.sleep(0.05)  # let t1 acquire the lock first
    t2 = threading.Thread(target=_fire)
    t2.start()
    t1.join(timeout=5)
    t2.join(timeout=5)

    assert sorted(results) == [200, 409]
    assert len(stub.calls) == 1


def test_concurrent_submissions_different_stories_do_not_serialize(client) -> None:  # type: ignore[no-untyped-def]
    story_a = _create_story(client)
    story_b = _create_story(client)
    _seed_hosted(client)
    # Both turns must meet inside orchestrate_turn. If the per-story locks (or
    # the ``asyncio.to_thread`` hand-off) serialized different stories, the
    # first caller would wait out the timeout alone and the barrier would
    # break -- so a green run is positive evidence of real overlap rather than
    # a wall-clock reading that also moves with runner load. Only the failure
    # path pays the timeout.
    barrier = threading.Barrier(2, timeout=5)
    stub = _StubOrchestrator(make_delivered_result, barrier=barrier)
    client.app.dependency_overrides[get_orchestrator] = lambda: stub

    results: dict[str, int] = {}

    def _fire(story_id: str) -> None:
        r = client.post(f"/api/stories/{story_id}/turns", json={"user_input": "x"})
        results[story_id] = r.status_code

    threads = [threading.Thread(target=_fire, args=(s,)) for s in (story_a, story_b)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=10)  # > the barrier timeout, so failure still converges

    assert not any(t.is_alive() for t in threads)
    assert results == {story_a: 200, story_b: 200}
    assert len(stub.calls) == 2
    assert stub.overlapped is True


def test_overlap_check_rejects_serialized_submissions(client) -> None:  # type: ignore[no-untyped-def]
    """Negative control for the test above: two submissions that are known to
    be serialized -- issued one after the other on this thread -- must leave
    ``overlapped`` False, so a green overlap assertion cannot be satisfied by
    two eventual successful responses alone.
    """
    story_a = _create_story(client)
    story_b = _create_story(client)
    _seed_hosted(client)
    barrier = threading.Barrier(2, timeout=0.2)
    stub = _StubOrchestrator(make_delivered_result, barrier=barrier)
    client.app.dependency_overrides[get_orchestrator] = lambda: stub

    for story_id in (story_a, story_b):
        resp = client.post(f"/api/stories/{story_id}/turns", json={"user_input": "x"})
        assert resp.status_code == 200, resp.text

    assert len(stub.calls) == 2
    assert stub.overlapped is False


def test_lock_released_after_delivered_non_delivered_and_error(client) -> None:  # type: ignore[no-untyped-def]
    story_id = _create_story(client)
    _seed_hosted(client)
    story_uuid = UUID(story_id)

    for result_factory in (make_delivered_result, make_pipeline_error_result):
        stub = _StubOrchestrator(result_factory)
        client.app.dependency_overrides[get_orchestrator] = lambda s=stub: s
        resp = client.post(f"/api/stories/{story_id}/turns", json={"user_input": "x"})
        assert resp.status_code == 200
        assert not client.app.state.story_locks[story_uuid].locked()

    def _raise(*args, **kwargs):  # type: ignore[no-untyped-def]
        raise RuntimeError("unexpected")

    stub = _StubOrchestrator(make_delivered_result)
    stub.orchestrate_turn = _raise  # type: ignore[method-assign]
    client.app.dependency_overrides[get_orchestrator] = lambda: stub
    # Starlette's TestClient re-raises exceptions handled only by the
    # top-level Exception handler (so uvicorn-style server logs still see
    # them); the route's `finally: lock.release()` already ran server-side
    # by the time it propagates here.
    with contextlib.suppress(RuntimeError):
        client.post(f"/api/stories/{story_id}/turns", json={"user_input": "x"})
    assert not client.app.state.story_locks[story_uuid].locked()


class _RaisingByokReadinessProvider:
    """Round 10 remediation (PR #126 P1) fixture: simulates a keyring/
    credential-retrieval failure inside ``is_byok_runnable`` -- the
    documented "never raises" contract is not actually upheld by
    ``_collect_available_byok_keys``'s unguarded ``credential_store.get(...)``
    call, so this is a realistic failure mode, not a hypothetical one."""

    def is_byok_runnable(self, sojourner_id: UUID) -> bool:
        raise RuntimeError("keyring backend unavailable")


def test_byok_readiness_failure_falls_back_to_hosted(client) -> None:  # type: ignore[no-untyped-def]
    """Round 10 remediation (PR #126 P1): a BYOK readiness probe failure must
    not block a Sojourner who also has runnable hosted access, and must not
    surface as a 500 -- select_access_path proceeds with byok_ready=False."""
    from afterworlds.api.deps import get_byok_readiness_provider

    story_id = _create_story(client)
    _seed_hosted(client)
    turn_id = uuid4()
    stub = _StubOrchestrator(lambda: make_delivered_result(turn_id))
    client.app.dependency_overrides[get_orchestrator] = lambda: stub
    client.app.dependency_overrides[get_byok_readiness_provider] = (
        lambda: _RaisingByokReadinessProvider()
    )

    resp = client.post(f"/api/stories/{story_id}/turns", json={"user_input": "hello"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["disposition"] == "delivered"
    assert body["turn_id"] == str(turn_id)
    assert len(stub.calls) == 1
    _, _, _, _, access_path = stub.calls[0]
    assert access_path.value == "hosted"


def test_byok_readiness_failure_with_no_hosted_access_returns_typed_error(
    client,  # type: ignore[no-untyped-def]
) -> None:
    """Round 10 remediation (PR #126 P1): with no runnable hosted path
    either, a BYOK readiness failure must still resolve to the normal typed
    access-path-blocked error, not an unhandled 500."""
    from afterworlds.api.deps import get_byok_readiness_provider

    story_id = _create_story(client)
    stub = _StubOrchestrator(make_pipeline_error_result)
    client.app.dependency_overrides[get_orchestrator] = lambda: stub
    client.app.dependency_overrides[get_byok_readiness_provider] = (
        lambda: _RaisingByokReadinessProvider()
    )

    resp = client.post(f"/api/stories/{story_id}/turns", json={"user_input": "hello"})
    assert resp.status_code == 403, resp.text
    assert resp.json()["error_code"] == "entitlement_blocked"
    assert stub.calls == []


def test_byok_readiness_failure_logs_warning_without_secret_material(
    client,  # type: ignore[no-untyped-def]
    monkeypatch,  # type: ignore[no-untyped-def]
) -> None:
    """Round 10 remediation (PR #126 P1): the fallback must be observable via
    a structured warning log carrying only sojourner_id/story_id/error class
    -- never raw credentials, provider secrets, key names, or keyring
    payloads. Spies on the route module's logger directly (not caplog) --
    ``_submit_turn_sync`` runs on a worker thread, and caplog's handler
    attachment is not reliably observed across that boundary (see
    ``test_each_settlement_write_failure_survives_turn`` above)."""
    from afterworlds.api.deps import get_byok_readiness_provider
    from afterworlds.api.routes import turns as turns_module

    logged: list[tuple] = []
    original_warning = turns_module.logger.warning

    def _spy_warning(*args, **kwargs):  # type: ignore[no-untyped-def]
        logged.append((args, kwargs))
        return original_warning(*args, **kwargs)

    monkeypatch.setattr(turns_module.logger, "warning", _spy_warning)

    story_id = _create_story(client)
    _seed_hosted(client)
    stub = _StubOrchestrator(lambda: make_delivered_result(uuid4()))
    client.app.dependency_overrides[get_orchestrator] = lambda: stub
    client.app.dependency_overrides[get_byok_readiness_provider] = (
        lambda: _RaisingByokReadinessProvider()
    )

    resp = client.post(f"/api/stories/{story_id}/turns", json={"user_input": "hello"})
    assert resp.status_code == 200, resp.text

    assert len(logged) == 1
    args, kwargs = logged[0]
    logged_text = " ".join(str(a) for a in args) + str(kwargs)
    assert kwargs["extra"]["error_class"] == "RuntimeError"
    assert kwargs["extra"]["sojourner_id"] == str(client.app.state.sojourner_id)
    assert kwargs["extra"]["story_id"] == story_id
    assert "keyring backend unavailable" not in logged_text


def test_turn_response_provider_refusal_carries_schema_version(
    client,  # type: ignore[no-untyped-def]
) -> None:
    # Round 10 remediation (PR #126 P2): ProviderRefusalSummaryDTO (embedded
    # in TurnSubmissionResponse) lacked schema_version, unlike every other
    # DTO.
    story_id = _create_story(client)
    _seed_hosted(client)
    stub = _StubOrchestrator(make_refused_by_provider_result)
    client.app.dependency_overrides[get_orchestrator] = lambda: stub

    resp = client.post(f"/api/stories/{story_id}/turns", json={"user_input": "hello"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["disposition"] == "refused_by_provider"
    assert body["provider_refusal"]["schema_version"] == 1
