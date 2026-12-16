"""A contest completed by the second participant's reroll (CRD Issue 15d,
ADR-015b Group 3 post-roll amendment): the reroll die carries the
resolution through real serialization, replay and audit."""

from __future__ import annotations

from typing import Any
from uuid import uuid4

import pytest
from pydantic import ValidationError

from afterworlds.models.rpg import ActionResolutionEvent, RollEventPayload
from afterworlds.pipeline.rpg.sequence import _check_contests, audit_rows
from tests.pipeline.rpg.test_rerolls import _contest_ledger


def _roundtrip(events: tuple[Any, ...]) -> tuple[ActionResolutionEvent, ...]:
    return tuple(
        ActionResolutionEvent.model_validate_json(e.model_dump_json()) for e in events
    )


def test_a_reroll_completing_a_contest_carries_its_resolution() -> None:
    events = _roundtrip(_contest_ledger("luck:0"))
    carriers = [e for e in events if getattr(e.payload, "contest_resolution", None)]
    assert len(carriers) == 1
    (carrier,) = carriers
    payload = carrier.payload
    assert isinstance(payload, RollEventPayload)
    reroll = payload.instruction_snapshot.reroll
    assert payload.instruction_snapshot.contest is None and reroll is not None
    resolution = payload.contest_resolution
    assert resolution is not None
    assert reroll.rerolls_step_id == resolution.participants[1].step_id
    assert carrier is events[-1]

    _check_contests(events, ())
    rows = audit_rows(events, uuid4())
    assert resolution.model_dump_json() in [r.contest_resolution_json for r in rows]


def test_a_detached_or_mismatched_reroll_carrier_is_refused() -> None:
    events = _contest_ledger("luck:0")
    payload = events[-1].payload
    assert isinstance(payload, RollEventPayload)
    resolution = payload.contest_resolution
    snapshot = payload.instruction_snapshot
    assert resolution is not None and snapshot.reroll is not None
    detached = snapshot.model_copy(
        update={
            "reroll": snapshot.reroll.model_copy(update={"rerolls_step_id": uuid4()})
        }
    )
    a, b = resolution.participants
    mismatched = resolution.model_copy(
        update={"participants": (a, b.model_copy(update={"step_id": uuid4()}))}
    )
    plain = snapshot.model_copy(update={"reroll": None})
    data = payload.model_dump()
    for name, update in {
        "rerolls another die": {"instruction_snapshot": detached.model_dump()},
        "names another second die": {"contest_resolution": mismatched.model_dump()},
        "not a reroll": {"instruction_snapshot": plain.model_dump()},
    }.items():
        with pytest.raises(ValidationError, match="only a roll of that contest"):
            RollEventPayload.model_validate({**data, **update})
            pytest.fail(f"accepted: {name}")
