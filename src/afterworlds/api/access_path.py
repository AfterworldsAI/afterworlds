"""DoR-E: the single tested access-path selection helper.

Access-path selection is server-derived per turn inside this one helper
(single choke point) -- route handlers never branch on access path directly
and the client never supplies ``access_path``.

The helper computes RUNNABLE paths, not merely licensed ones:
  - hosted runnable = ``AccessPathStatus.hosted_turn_available``
  - BYOK runnable = ``AccessPathStatus.byok_turn_available`` AND the Issue
    14a credential-readiness seam (``ByokCredentialReadinessProvider.
    is_byok_runnable``) reports usable BYOK credentials/route configuration

Selection: neither runnable -> typed block (``ENTITLEMENT_BLOCKED`` if no
entitlement path exists at all; ``BYOK_CREDENTIALS_REQUIRED`` if BYOK is
licensed but not credential-ready and hosted is not runnable either) ->
exactly one runnable -> that path -> both runnable -> BYOK over hosted (v1).
No user preference state (Issue 20 territory).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol
from uuid import UUID

from sqlalchemy.orm import Session, sessionmaker

from afterworlds.api.errors import ApiErrorCode
from afterworlds.entitlement.enums import HostedUnavailableReason, RuntimeAccessPath
from afterworlds.entitlement.models import AccessPathStatus

logger = logging.getLogger("afterworlds.api.access_path")


@dataclass(frozen=True)
class AccessPathSelection:
    """Result of the DoR-E selection matrix.

    ``access_path`` is None iff selection is blocked, in which case
    ``blocked_error_code`` names the typed error the caller must surface
    before any pipeline work runs.
    """

    access_path: RuntimeAccessPath | None
    blocked_error_code: ApiErrorCode | None
    hosted_unavailable_reason: HostedUnavailableReason | None
    #: Hosted was runnable only by the held-correction waiver: the Turn may
    #: be delivered only as that correction's own.
    correction_only: bool = False
    #: Hosted was runnable only because the Turn's OOC question names a
    #: result whose records disagree: it may be delivered only as that
    #: question's OOC Turn, confirming the error.
    ooc_error_only: bool = False


def select_access_path(
    status: AccessPathStatus,
    byok_credential_ready: bool,
    *,
    correction_waiver: bool = False,
    ooc_error_waiver: bool = False,
) -> AccessPathSelection:
    """Apply the DoR-E runnable-path matrix. Pure function -- no I/O.

    ``correction_waiver`` (CRD Issue 15d, Owner decision of 2026-12-08): the
    caller has read a held sheet correction for the Turn's story, so an
    active hosted subscription whose only obstacle is an exhausted balance is
    runnable; Afterworlds covers that Turn and it may do nothing else. No
    subscription, an inactive one, and BYOK precedence are unchanged.

    ``ooc_error_waiver`` (CRD Issue 15d, #231, ADR-013): the caller's
    read-only OOC check found the Turn's question names a result whose
    records disagree, an Afterworlds error, so the same exhausted balance
    alone does not block that diagnostic Turn."""
    byok_runnable = status.byok_turn_available and byok_credential_ready
    waived = (
        (correction_waiver or ooc_error_waiver)
        and not status.hosted_turn_available
        and status.hosted_unavailable_reason
        is HostedUnavailableReason.CREDITS_EXHAUSTED
    )
    hosted_runnable = status.hosted_turn_available or waived

    if byok_runnable:
        return AccessPathSelection(RuntimeAccessPath.BYOK, None, None)
    if hosted_runnable:
        return AccessPathSelection(
            RuntimeAccessPath.HOSTED,
            None,
            None,
            correction_only=waived and correction_waiver,
            ooc_error_only=waived and ooc_error_waiver,
        )

    if status.byok_turn_available and not byok_credential_ready:
        return AccessPathSelection(
            None,
            ApiErrorCode.BYOK_CREDENTIALS_REQUIRED,
            status.hosted_unavailable_reason,
        )
    return AccessPathSelection(
        None, ApiErrorCode.ENTITLEMENT_BLOCKED, status.hosted_unavailable_reason
    )


class ByokReadinessProbe(Protocol):
    def is_byok_runnable(self, sojourner_id: UUID) -> bool: ...


class ServerHostedByokUnavailable:
    """Remote deployment readiness (prerequisite #205 §3, ADR-021 D9).

    The server holds no BYOK credential store and never reads a device, so
    BYOK is never runnable server-side: no hosted BYOK execution model."""

    def is_byok_runnable(self, sojourner_id: UUID) -> bool:  # noqa: ARG002
        return False


def probe_byok_readiness(
    provider: ByokReadinessProbe,
    sojourner_id: UUID,
    log_extra: dict[str, str] | None = None,
    log: logging.Logger = logger,
) -> bool | None:
    """The BYOK readiness probe shared by turn selection and the account view.

    ``None`` means the probe failed; turn selection treats that as not
    runnable, and the account view reports it as unknown.

    Readiness is a pre-selection probe, not the credential validation/repair
    owner -- a keyring/retrieval failure here must not block a Sojourner who
    also has hosted access (or turn the request into a 500 when neither path
    is available; the normal "no runnable access path" typed error already
    covers that). Never log raw credentials, provider secrets, key names, or
    keyring payloads -- error class only. ``log`` lets a caller keep the
    warning on its own logger (the turn route keeps its historical one).
    """
    try:
        return provider.is_byok_runnable(sojourner_id)
    except Exception as exc:  # noqa: BLE001
        log.warning(
            "byok readiness check failed; treating BYOK as not runnable",
            extra={
                "sojourner_id": str(sojourner_id),
                **(log_extra or {}),
                "error_class": type(exc).__name__,
            },
        )
        return None


def probe_held_correction(
    session_factory: sessionmaker[Session],
    story_id: UUID,
    log: logging.Logger = logger,
) -> bool:
    """Whether the story holds a sheet correction for the GameMaster, read
    from its own event log and sheet, never from the client (CRD Issue 15d,
    the ``correction_waiver`` input). A hold that cannot be read admits
    nothing: the Turn is selected as any other.

    Read in its own session, closed without commit, as the orchestrator's
    loader reads it: resolving the sheet's binding may stage a write that
    must not hold the database through the Turn."""
    from afterworlds.services import rpg_sheet  # noqa: PLC0415

    try:
        now = datetime.now(UTC).isoformat()
        with session_factory() as session:
            return rpg_sheet.held_correction(session, story_id, now=now) is not None
    except Exception as exc:  # noqa: BLE001
        log.warning(
            "held sheet correction could not be read for access selection",
            extra={"story_id": str(story_id), "error_class": type(exc).__name__},
        )
        return False


def probe_ooc_error(
    session_factory: sessionmaker[Session],
    story_id: UUID,
    text: str,
    log: logging.Logger = logger,
) -> bool:
    """Whether *text* is an RPG OOC anomaly question whose one outcome the
    story's records contradict (CRD Issue 15d, #231, the ``ooc_error_waiver``
    input): the same code-only check the OOC Turn runs, before any provider
    call. Reads only, rolled back; no session is opened for any other text.
    A check that cannot be read admits nothing.

    Only access depends on it: the Turn's own check decides the bill."""
    from afterworlds.models.enums import OocVerdict  # noqa: PLC0415
    from afterworlds.pipeline.rpg import ooc_outcomes  # noqa: PLC0415

    question = ooc_outcomes.anomaly(text)
    if question is None:
        return False
    try:
        session = session_factory()
        try:
            found = ooc_outcomes.reply(session, story_id, question)
        finally:
            session.rollback()
            session.close()
    except Exception as exc:  # noqa: BLE001
        log.warning(
            "ooc anomaly check could not be read for access selection",
            extra={"story_id": str(story_id), "error_class": type(exc).__name__},
        )
        return False
    return found.verdict is OocVerdict.ERROR


class NoServerCredentials:
    """The remote deployment's ``CredentialStore`` (prerequisite #205 §3).

    Holds nothing and refuses writes, so even a caller below HTTP access
    selection cannot obtain or plant a BYOK key server-side: BYOK resolution
    fails closed with "no configured credentials"."""

    def get(self, sojourner_id: UUID, provider_name: str) -> str | None:  # noqa: ARG002
        return None

    def set(
        self, sojourner_id: UUID, provider_name: str, key: str
    ) -> None:  # noqa: ARG002
        raise PermissionError("the remote service never stores BYOK keys")

    def delete(self, sojourner_id: UUID, provider_name: str) -> None:  # noqa: ARG002
        return None

    def has(self, sojourner_id: UUID, provider_name: str) -> bool:  # noqa: ARG002
        return False
