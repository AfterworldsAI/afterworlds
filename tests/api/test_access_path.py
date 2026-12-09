"""DoR-E: the full runnable-path selection matrix, in one tested helper."""

from __future__ import annotations

from decimal import Decimal
from uuid import uuid4

import pytest

from afterworlds.api.access_path import select_access_path
from afterworlds.api.errors import ApiErrorCode
from afterworlds.entitlement.enums import HostedUnavailableReason, RuntimeAccessPath
from afterworlds.entitlement.models import AccessPathStatus


def _status(
    *,
    hosted: bool,
    byok_licensed: bool,
    hosted_unavailable_reason: HostedUnavailableReason | None = None,
) -> AccessPathStatus:
    return AccessPathStatus(
        sojourner_id=uuid4(),
        hosted_turn_available=hosted,
        byok_turn_available=byok_licensed,
        cloud_services_active=False,
        hosted_credit_balance=Decimal("0"),
        top_up_credit_balance=Decimal("0"),
        total_hosted_credit_balance=Decimal("0"),
        hosted_unavailable_reason=hosted_unavailable_reason,
        cloud_services_lapsed=False,
    )


@pytest.mark.parametrize(
    ("hosted", "byok_licensed", "byok_ready", "expected_path", "expected_error"),
    [
        (False, True, True, RuntimeAccessPath.BYOK, None),
        (False, True, False, None, ApiErrorCode.BYOK_CREDENTIALS_REQUIRED),
        (True, True, False, RuntimeAccessPath.HOSTED, None),
        (True, True, True, RuntimeAccessPath.BYOK, None),
        (True, False, False, RuntimeAccessPath.HOSTED, None),
        (False, False, False, None, ApiErrorCode.ENTITLEMENT_BLOCKED),
    ],
)
def test_dor_e_runnable_path_matrix(
    hosted: bool,
    byok_licensed: bool,
    byok_ready: bool,
    expected_path: RuntimeAccessPath | None,
    expected_error: ApiErrorCode | None,
) -> None:
    status = _status(hosted=hosted, byok_licensed=byok_licensed)
    selection = select_access_path(status, byok_ready)
    assert selection.access_path == expected_path
    assert selection.blocked_error_code == expected_error


@pytest.mark.parametrize(
    ("reason", "byok_licensed", "byok_ready", "expected_path", "correction_only"),
    [
        # An exhausted balance alone does not block the held correction.
        (
            HostedUnavailableReason.CREDITS_EXHAUSTED,
            False,
            False,
            RuntimeAccessPath.HOSTED,
            True,
        ),
        # A licensed BYOK without credentials does not stop it either.
        (
            HostedUnavailableReason.CREDITS_EXHAUSTED,
            True,
            False,
            RuntimeAccessPath.HOSTED,
            True,
        ),
        # Runnable BYOK keeps precedence; nothing is waived.
        (
            HostedUnavailableReason.CREDITS_EXHAUSTED,
            True,
            True,
            RuntimeAccessPath.BYOK,
            False,
        ),
        (HostedUnavailableReason.SUBSCRIPTION_INACTIVE, False, False, None, False),
        (HostedUnavailableReason.NO_SUBSCRIPTION, False, False, None, False),
    ],
)
def test_the_held_correction_waiver_admits_only_an_exhausted_balance(
    reason: HostedUnavailableReason,
    byok_licensed: bool,
    byok_ready: bool,
    expected_path: RuntimeAccessPath | None,
    correction_only: bool,
) -> None:
    status = _status(
        hosted=False, byok_licensed=byok_licensed, hosted_unavailable_reason=reason
    )
    selection = select_access_path(status, byok_ready, correction_waiver=True)
    assert selection.access_path == expected_path
    assert selection.correction_only is correction_only
    # Without a held correction the same status selects as before.
    assert select_access_path(status, byok_ready).correction_only is False


@pytest.mark.parametrize(
    ("reason", "byok_ready", "expected_path", "ooc_error_only"),
    [
        (
            HostedUnavailableReason.CREDITS_EXHAUSTED,
            False,
            RuntimeAccessPath.HOSTED,
            True,
        ),
        (
            HostedUnavailableReason.CREDITS_EXHAUSTED,
            True,
            RuntimeAccessPath.BYOK,
            False,
        ),
        (HostedUnavailableReason.SUBSCRIPTION_INACTIVE, False, None, False),
        (HostedUnavailableReason.NO_SUBSCRIPTION, False, None, False),
    ],
)
def test_a_confirmed_error_question_admits_only_an_exhausted_balance(
    reason: HostedUnavailableReason,
    byok_ready: bool,
    expected_path: RuntimeAccessPath | None,
    ooc_error_only: bool,
) -> None:
    """CRD Issue 15d (#231): the OOC check's confirmed error is the same
    narrow exception as a held correction, and never marks the Turn
    correction-only."""
    status = _status(
        hosted=False, byok_licensed=byok_ready, hosted_unavailable_reason=reason
    )
    selection = select_access_path(status, byok_ready, ooc_error_waiver=True)
    assert selection.access_path == expected_path
    assert (selection.ooc_error_only, selection.correction_only) == (
        ooc_error_only,
        False,
    )
    both = select_access_path(
        status, byok_ready, correction_waiver=True, ooc_error_waiver=True
    )
    assert (both.ooc_error_only, both.correction_only) == (
        ooc_error_only,
        ooc_error_only,
    )
    assert not select_access_path(
        _status(hosted=True, byok_licensed=False), False, ooc_error_waiver=True
    ).ooc_error_only


def test_an_available_hosted_path_is_never_correction_only() -> None:
    status = _status(hosted=True, byok_licensed=False)
    selection = select_access_path(status, False, correction_waiver=True)
    assert (selection.access_path, selection.correction_only) == (
        RuntimeAccessPath.HOSTED,
        False,
    )


def test_blocked_selection_carries_hosted_unavailable_reason() -> None:
    status = _status(
        hosted=False,
        byok_licensed=False,
        hosted_unavailable_reason=HostedUnavailableReason.CREDITS_EXHAUSTED,
    )
    selection = select_access_path(status, byok_credential_ready=False)
    assert selection.access_path is None
    assert selection.blocked_error_code == ApiErrorCode.ENTITLEMENT_BLOCKED
    assert (
        selection.hosted_unavailable_reason == HostedUnavailableReason.CREDITS_EXHAUSTED
    )
