"""RPG product startup routes (ADR-015c).

Typed phase confirmations against the displayed revision. Each runs under the
story's turn lock (a held lock is ``409 turn_in_flight``), makes no provider
call and settles nothing. Setup conversation itself goes through ordinary
``POST .../turns``.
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
    RpgAcceptCharacterRequest,
    RpgChooseOriginRequest,
    RpgCompleteSetupRequest,
    RpgConfirmWorldRequest,
    RpgSelectRulesPackageRequest,
    RpgSetupViewDTO,
)
from afterworlds.api.errors import API_ERROR_RESPONSES
from afterworlds.api.rpg_setup import now, read_setup_view, run_setup_operation
from afterworlds.services import rpg_setup

router = APIRouter(
    prefix="/api/stories", tags=["rpg-setup"], route_class=AdmittedWorkerRoute
)


@router.get(
    "/{story_id}/rpg/setup",
    response_model=RpgSetupViewDTO,
    responses=API_ERROR_RESPONSES,
)
async def get_rpg_setup(story_id: UUID, request: Request) -> RpgSetupViewDTO:
    # The read can commit retained setup state: its worker owns a fence lease.
    return await run_admitted_worker(
        None, read_setup_view, request.app.state.session_factory, story_id
    )


@router.post(
    "/{story_id}/rpg/setup/confirm-world",
    response_model=RpgSetupViewDTO,
    responses=API_ERROR_RESPONSES,
)
async def confirm_world(
    story_id: UUID,
    body: RpgConfirmWorldRequest,
    request: Request,
    lock: asyncio.Lock = Depends(get_story_lock),
) -> RpgSetupViewDTO:
    return await run_under_story_lock(
        lock,
        run_setup_operation,
        request.app.state.session_factory,
        story_id,
        lambda s: rpg_setup.confirm_world(s, story_id, body.expected_world_revision),
    )


@router.post(
    "/{story_id}/rpg/setup/rules-package",
    response_model=RpgSetupViewDTO,
    responses=API_ERROR_RESPONSES,
)
async def select_rules_package(
    story_id: UUID,
    body: RpgSelectRulesPackageRequest,
    request: Request,
    lock: asyncio.Lock = Depends(get_story_lock),
) -> RpgSetupViewDTO:
    return await run_under_story_lock(
        lock,
        run_setup_operation,
        request.app.state.session_factory,
        story_id,
        lambda s: rpg_setup.select_package(s, story_id, body.package_uuid, now=now()),
    )


@router.post(
    "/{story_id}/rpg/setup/accept-character",
    response_model=RpgSetupViewDTO,
    responses=API_ERROR_RESPONSES,
)
async def accept_character(
    story_id: UUID,
    body: RpgAcceptCharacterRequest,
    request: Request,
    lock: asyncio.Lock = Depends(get_story_lock),
) -> RpgSetupViewDTO:
    return await run_under_story_lock(
        lock,
        run_setup_operation,
        request.app.state.session_factory,
        story_id,
        lambda s: rpg_setup.accept_character(
            s,
            story_id,
            body.expected_candidate_revision,
            now=now(),
            primal_strength=tuple(body.primal_strength),
            persistent_rage_hidden_initiative=body.persistent_rage_hidden_initiative,
            base_armor_class=body.base_armor_class,
            heroic_inspiration_hidden_reroll=body.heroic_inspiration_hidden_reroll,
            relentless_endurance_hidden_drop=body.relentless_endurance_hidden_drop,
            heroic_warrior_hidden_turn=body.heroic_warrior_hidden_turn,
            sneak_attack_hidden_hit=body.sneak_attack_hidden_hit,
            uncanny_metabolism_hidden_initiative=(
                body.uncanny_metabolism_hidden_initiative
            ),
            alert_hidden_initiative=body.alert_hidden_initiative,
            savage_attacker_hidden_hit=body.savage_attacker_hidden_hit,
            tactical_mind_hidden_fail=body.tactical_mind_hidden_fail,
        ),
    )


@router.post(
    "/{story_id}/rpg/setup/origin-choice",
    response_model=RpgSetupViewDTO,
    responses=API_ERROR_RESPONSES,
)
async def choose_origin(
    story_id: UUID,
    body: RpgChooseOriginRequest,
    request: Request,
    lock: asyncio.Lock = Depends(get_story_lock),
) -> RpgSetupViewDTO:
    return await run_under_story_lock(
        lock,
        run_setup_operation,
        request.app.state.session_factory,
        story_id,
        lambda s: rpg_setup.choose_origin(
            s,
            story_id,
            body.expected_candidate_revision,
            tuple(body.choose),
            now=now(),
        ),
    )


@router.post(
    "/{story_id}/rpg/setup/complete",
    response_model=RpgSetupViewDTO,
    responses=API_ERROR_RESPONSES,
)
async def complete_setup(
    story_id: UUID,
    body: RpgCompleteSetupRequest,
    request: Request,
    lock: asyncio.Lock = Depends(get_story_lock),
) -> RpgSetupViewDTO:
    return await run_under_story_lock(
        lock,
        run_setup_operation,
        request.app.state.session_factory,
        story_id,
        lambda s: rpg_setup.complete_setup(
            s, story_id, body.expected_configuration_revision, now=now()
        ),
    )
