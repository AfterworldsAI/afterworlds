"""RPG sheet review and repair in play (CRD Issue 15d, AC2).

The player reads their character's revision, what is wrong with its Hit
Point maximum and why no level can be gained; and supplies missing Hit Point
evidence against the reviewed revision. The repair runs under the story's
turn lock (a held lock is ``409 turn_in_flight``), makes no provider call
and settles nothing. There is no advancement route: see
``services.rpg_sheet.advancement_blockers``.
"""

from __future__ import annotations

import asyncio
from uuid import UUID

from fastapi import APIRouter, Depends, Request

from afterworlds.api.deps import (
    AdmittedWorkerRoute,
    get_story_lock,
    run_admitted_worker,
    run_under_story_lock,
)
from afterworlds.api.dto import RpgSheetRepairRequest, RpgSheetViewDTO
from afterworlds.api.errors import API_ERROR_RESPONSES
from afterworlds.api.rpg_sheet import read_sheet_view, run_sheet_repair

router = APIRouter(
    prefix="/api/stories", tags=["rpg-sheet"], route_class=AdmittedWorkerRoute
)


@router.get(
    "/{story_id}/rpg/sheet",
    response_model=RpgSheetViewDTO,
    responses=API_ERROR_RESPONSES,
)
async def get_rpg_sheet(story_id: UUID, request: Request) -> RpgSheetViewDTO:
    # The read can commit a retained binding version: its worker owns a lease.
    return await run_admitted_worker(
        None, read_sheet_view, request.app.state.session_factory, story_id
    )


@router.post(
    "/{story_id}/rpg/sheet/repair",
    response_model=RpgSheetViewDTO,
    responses=API_ERROR_RESPONSES,
)
async def repair_rpg_sheet(
    story_id: UUID,
    body: RpgSheetRepairRequest,
    request: Request,
    lock: asyncio.Lock = Depends(get_story_lock),
) -> RpgSheetViewDTO:
    return await run_under_story_lock(
        lock,
        run_sheet_repair,
        request.app.state.session_factory,
        story_id,
        body,
    )
