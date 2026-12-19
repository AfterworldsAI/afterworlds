"""RPG sheet review, repair and advancement in play (CRD Issue 15d, AC2).

The player reads their character's revision, what is wrong with its Hit
Point maximum, their Experience Points against the next level, and the next
level in each class held; supplies missing Hit Point evidence; and gains a
level the GameMaster's awards have reached, against the reviewed revision.
Repair and advancement run under the story's turn lock (a held lock is
``409 turn_in_flight``) and make no provider call. No route awards
Experience Points: that is the GameMaster's, in a delivered Turn.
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
from afterworlds.api.dto import (
    RpgBaseArmorClassRequest,
    RpgHeroicInspirationPreferenceRequest,
    RpgPrimalPreferenceRequest,
    RpgSheetAdvanceRequest,
    RpgSheetRepairRequest,
    RpgSheetViewDTO,
)
from afterworlds.api.errors import API_ERROR_RESPONSES
from afterworlds.api.rpg_sheet import RpgSheet

router = APIRouter(
    prefix="/api/stories", tags=["rpg-sheet"], route_class=AdmittedWorkerRoute
)


def _sheet(request: Request) -> RpgSheet:
    # Remotely a ScopedSeam: it forwards RpgSheet's methods, same signatures.
    sheet: RpgSheet = request.app.state.rpg_sheet
    return sheet


@router.get(
    "/{story_id}/rpg/sheet",
    response_model=RpgSheetViewDTO,
    responses=API_ERROR_RESPONSES,
)
async def get_rpg_sheet(story_id: UUID, request: Request) -> RpgSheetViewDTO:
    # The read can commit a retained binding version: its worker owns a lease.
    return await run_admitted_worker(None, _sheet(request).view, story_id)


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
    return await run_under_story_lock(lock, _sheet(request).repair, story_id, body)


@router.post(
    "/{story_id}/rpg/sheet/advance",
    response_model=RpgSheetViewDTO,
    responses=API_ERROR_RESPONSES,
)
async def advance_rpg_sheet(
    story_id: UUID,
    body: RpgSheetAdvanceRequest,
    request: Request,
    lock: asyncio.Lock = Depends(get_story_lock),
) -> RpgSheetViewDTO:
    return await run_under_story_lock(lock, _sheet(request).advance, story_id, body)


@router.post(
    "/{story_id}/rpg/sheet/primal-preference",
    response_model=RpgSheetViewDTO,
    responses=API_ERROR_RESPONSES,
)
async def set_rpg_primal_preference(
    story_id: UUID,
    body: RpgPrimalPreferenceRequest,
    request: Request,
    lock: asyncio.Lock = Depends(get_story_lock),
) -> RpgSheetViewDTO:
    # Between checks only: under the turn lock, like every sheet change.
    return await run_under_story_lock(
        lock, _sheet(request).primal_preference, story_id, body
    )


@router.post(
    "/{story_id}/rpg/sheet/heroic-inspiration-preference",
    response_model=RpgSheetViewDTO,
    responses=API_ERROR_RESPONSES,
)
async def set_rpg_heroic_inspiration_preference(
    story_id: UUID,
    body: RpgHeroicInspirationPreferenceRequest,
    request: Request,
    lock: asyncio.Lock = Depends(get_story_lock),
) -> RpgSheetViewDTO:
    # Between rolls only, like every sheet change; a hidden roll never asks.
    return await run_under_story_lock(
        lock, _sheet(request).heroic_inspiration_preference, story_id, body
    )


@router.post(
    "/{story_id}/rpg/sheet/base-armor-class",
    response_model=RpgSheetViewDTO,
    responses=API_ERROR_RESPONSES,
)
async def set_rpg_base_armor_class(
    story_id: UUID,
    body: RpgBaseArmorClassRequest,
    request: Request,
    lock: asyncio.Lock = Depends(get_story_lock),
) -> RpgSheetViewDTO:
    # Between rolls only: an incoming attack reads it and never asks.
    return await run_under_story_lock(
        lock, _sheet(request).base_armor_class, story_id, body
    )
