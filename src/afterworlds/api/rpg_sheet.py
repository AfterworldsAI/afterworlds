"""Seam between the RPG sheet routes and the sheet revision owner (CRD
Issue 15d, AC2).

Builds the player's view of their own character and translates the owner's
typed refusals into the single API error envelope. A refusal rolls back, so
nothing is written. Routes stay thin (Binding Decision 2).

The routes reach it through :class:`RpgSheet` on ``app.state``. In a remote
deployment that object is wrapped in the ``ScopedSeam`` the orchestrator and
RPG action seams use (ADR-021 D6/D8), so a direct call with no trusted scope
or another account's scope is refused before a sheet is read or written.
"""

from __future__ import annotations

import logging
from dataclasses import replace
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy.orm import Session, sessionmaker

from afterworlds.api.dto import (
    RpgBaseArmorClassRequest,
    RpgDieRequestDTO,
    RpgGrantChoiceDTO,
    RpgGrantExchangeDTO,
    RpgGrantFindingDTO,
    RpgGrantOptionDTO,
    RpgHeroicInspirationPreferenceRequest,
    RpgHitPointAskDTO,
    RpgLevelGainDTO,
    RpgLevelOfferDTO,
    RpgLevelOrderAskDTO,
    RpgPrimalPreferenceRequest,
    RpgSheetAdvanceRequest,
    RpgSheetProblemDTO,
    RpgSheetRepairProposalDTO,
    RpgSheetRepairRequest,
    RpgSheetViewDTO,
    RpgSpecializationOptionDTO,
    RpgSpecializationRequestDTO,
)
from afterworlds.api.errors import ApiErrorCode, ApiErrorResponse
from afterworlds.api.rpg_setup import now, require_rpg_story
from afterworlds.models.dnd5e_state import HitPointGain, SkillSpecialization
from afterworlds.pipeline.rpg import advancement, trait_legality
from afterworlds.pipeline.rpg import proficiency_legality as pl
from afterworlds.pipeline.rpg.dice import DiceService, SystemRandomDiceService
from afterworlds.services import rpg_sheet
from afterworlds.services.dnd5e_state import validation
from afterworlds.services.dnd5e_state.errors import (
    AffectedEventsPendingError,
    BindingRefusedError,
    InvalidStateError,
    StaleRevisionError,
    StateServiceError,
    SubjectNotFoundError,
)

logger = logging.getLogger(__name__)


def _refusal(exc: StateServiceError) -> ApiErrorResponse:
    if isinstance(exc, SubjectNotFoundError):
        return ApiErrorResponse(
            409,
            ApiErrorCode.SETUP_REQUIRED,
            "This story has no accepted character sheet yet.",
        )
    if isinstance(exc, StaleRevisionError):
        return ApiErrorResponse(
            409,
            ApiErrorCode.SHEET_REVISION_STALE,
            "The sheet changed since you reviewed it. Nothing was saved.",
        )
    if isinstance(exc, AffectedEventsPendingError):
        return ApiErrorResponse(409, ApiErrorCode.TURN_IN_FLIGHT, str(exc))
    if isinstance(exc, BindingRefusedError):
        return ApiErrorResponse(
            409,
            ApiErrorCode.SHEET_AUTHORITY_UNAVAILABLE,
            "This character's Rules Package binding is not current, so the "
            "sheet cannot be checked or changed under it.",
            detail={"outcome": exc.outcome.value},
        )
    if isinstance(exc, InvalidStateError):
        return ApiErrorResponse(
            422,
            ApiErrorCode.VALIDATION_FAILED,
            "The sheet was not changed.",
            detail={"problems": "; ".join(f.detail for f in exc.failures)},
        )
    raise exc


def _option(grant: pl.Grant) -> RpgGrantOptionDTO:
    return RpgGrantOptionDTO(key=pl.grant_key(grant), label=pl.describe(grant))


def _exchange(e: pl.Exchange) -> RpgGrantExchangeDTO:
    return RpgGrantExchangeDTO(
        key=pl.grant_key(e.grant),
        label=f"{pl.describe(e.grant)} from {pl.where(e.grant.source)}",
        choice=e.choice,
        first=e.first,
        then=list(e.then),
        # Each names the choice it fills, so the player sees which one changes.
        replacements=[
            RpgGrantOptionDTO(
                key=pl.grant_key(r),
                label=f"{pl.describe(r)} for {pl.where(r.source)}",
            )
            for r in e.replacements
        ],
    )


def _picks(body: RpgSpecializationRequestDTO | None) -> advancement.LevelPicks:
    if body is None:
        return advancement.LevelPicks()
    return advancement.LevelPicks(
        specialize=body.skill, domain=body.domain, forgo=body.forgo
    )


def _domains(
    offered: tuple[SkillSpecialization, ...],
) -> list[RpgSpecializationOptionDTO]:
    return [
        RpgSpecializationOptionDTO(skill=s.skill.value, domain=s.domain)
        for s in offered
        if s.skill is not None and s.domain is not None
    ]


def _offer(o: rpg_sheet.LevelOffer) -> RpgLevelOfferDTO:
    fields = vars(o) | {
        "primal_knowledge_options": [_option(g) for g in o.primal_knowledge_options],
        "primal_knowledge_exchanges": [
            _exchange(e) for e in o.primal_knowledge_exchanges
        ],
        "primal_knowledge_specialize": _domains(o.primal_knowledge_specialize),
        "primal_strength_options": [s.value for s in o.primal_strength_options],
        "gain_choices": [
            RpgGrantChoiceDTO(
                source=c.source,
                kind=c.kind,
                remaining=c.remaining,
                options=[
                    RpgGrantOptionDTO(key=x.key, label=x.label) for x in c.options
                ],
            )
            for c in o.gain_choices
        ],
    }
    return RpgLevelOfferDTO.model_validate(fields)


def _view(
    review: rpg_sheet.SheetReview,
    proposal: rpg_sheet.RepairProposal | None,
    gain: rpg_sheet.LevelGain | None = None,
) -> RpgSheetViewDTO:
    state = review.stored.state
    hit_points = state.hit_points
    return RpgSheetViewDTO(
        sheet_revision=review.stored.revision,
        level=len(state.level_history or ()),
        experience_points=state.experience_points,
        maximum_hp=None if hit_points is None else hit_points.maximum,
        current_hp=None if hit_points is None else hit_points.current,
        problems=[
            RpgSheetProblemDTO(code=f.code.value, path=f.path, detail=f.detail)
            for f in review.problems
        ],
        level_order_ask=[
            RpgLevelOrderAskDTO(class_record_key=a.class_record_key, levels=a.levels)
            for a in review.order_ask
        ],
        grant_problems=[
            RpgSheetProblemDTO(code=f.code.value, path=f.path, detail=f.detail)
            for f in review.grant_problems
        ],
        grant_choices=[
            RpgGrantChoiceDTO(
                source=pl.where(c.source),
                kind=c.kind,
                remaining=c.remaining,
                options=[
                    RpgGrantOptionDTO(
                        key=pl.grant_key(o.grant),
                        label=pl.describe(o.grant),
                        overlap=o.overlap,
                    )
                    for o in c.options
                ],
            )
            for c in review.choices
        ]
        + [
            RpgGrantChoiceDTO(
                source=pl.where(c.source),
                kind=c.vocabulary.replace("_", " "),
                remaining=1,
                options=[
                    RpgGrantOptionDTO(
                        key=trait_legality.choice_key(c.vocabulary, v),
                        label=v.replace("_", " ").title(),
                    )
                    for v in c.values
                ],
            )
            for c in review.origin_choices
        ]
        + [
            RpgGrantChoiceDTO(
                source=c.source,
                kind=c.kind,
                remaining=c.remaining,
                options=[
                    RpgGrantOptionDTO(key=o.key, label=o.label) for o in c.options
                ],
            )
            for c in review.order_choices
        ]
        + [
            RpgGrantChoiceDTO(
                source=c.source,
                kind=c.kind,
                remaining=c.remaining,
                options=[
                    RpgGrantOptionDTO(key=o.key, label=o.label) for o in c.options
                ],
            )
            for c in (
                *review.mastery_choices,
                *review.build_choices,
                *review.option_choices,
            )
        ]
        + [
            RpgGrantChoiceDTO(
                source=c.source,
                kind=c.kind,
                remaining=c.remaining,
                options=[
                    RpgGrantOptionDTO(key=o.key, label=o.label) for o in c.options
                ],
            )
            for c in review.style_choices
        ]
        + [
            RpgGrantChoiceDTO(
                source=c.label,
                kind="subclass",
                remaining=1,
                options=[
                    RpgGrantOptionDTO(key=o.key, label=o.label) for o in c.options
                ],
            )
            for c in review.subclass_choices
        ]
        + [
            # A choice the subclass opens is made with it, in the same request.
            RpgGrantChoiceDTO(
                source=f"{o.class_label} subclass {o.label}: {pl.where(p.source)}",
                kind=f"{p.kind} (with this subclass)",
                remaining=p.remaining,
                options=[
                    RpgGrantOptionDTO(
                        key=pl.grant_key(g.grant),
                        label=pl.describe(g.grant),
                        overlap=g.overlap,
                    )
                    for g in p.options
                ],
            )
            for c in review.subclass_choices
            for o in c.options
            for p in o.choices
        ]
        + [
            # A standing feature option it opens (Hunter's Prey), likewise.
            RpgGrantChoiceDTO(
                source=f"{o.class_label} subclass {o.label}: {f.source}",
                kind=f"{f.kind} (with this subclass)",
                remaining=f.remaining,
                options=[
                    RpgGrantOptionDTO(key=x.key, label=x.label) for x in f.options
                ],
            )
            for c in review.subclass_choices
            for o in c.options
            for f in o.feature_options
        ]
        + [
            # A preference is set with its subclass, in the same request.
            RpgGrantChoiceDTO(
                source=f"{o.class_label} subclass {o.label}",
                kind="standing preference (optional, with this subclass)",
                remaining=1,
                options=[
                    RpgGrantOptionDTO(
                        key=o.preference_key(field),
                        label=advancement.preference_label(field),
                    )
                ],
            )
            for c in review.subclass_choices
            for o in c.options
            for field in o.preferences
        ],
        grant_findings=[
            RpgGrantFindingDTO(
                key=pl.grant_key(f.grant),
                label=f"{pl.describe(f.grant)} from {pl.where(f.grant.source)}",
                problem=f.problem,
                evidence=f.evidence,
                removable=f.removable,
            )
            for f in review.findings
        ]
        + [
            RpgGrantFindingDTO(
                key=trait_legality.key(f.grant),
                label=f"{trait_legality.describe(f.grant)} from "
                f"{pl.where(f.grant.source)}",
                problem=f.problem,
                evidence=f.evidence,
                removable=True,
            )
            for f in review.trait_findings
        ]
        + [
            RpgGrantFindingDTO(
                key=f.key,
                label=f.label,
                problem=f.problem,
                evidence=f.evidence,
                removable=True,
            )
            for f in review.subclass_findings
        ]
        + [
            RpgGrantFindingDTO(
                key=f.key,
                label=f.label,
                problem=f.problem,
                evidence=f.evidence,
                removable=True,
            )
            for f in (*review.mastery_findings, *review.build_findings)
        ]
        + [
            RpgGrantFindingDTO(
                key=f.key,
                label=f.label,
                problem=f.problem,
                evidence=f.evidence,
                removable=True,
            )
            for f in review.style_findings
        ],
        grant_overlaps=list(review.overlaps),
        grant_exchanges=[_exchange(e) for e in review.exchanges],
        grant_specialize=(
            None if review.specialize is None else _domains(review.specialize)
        ),
        grant_fallback_blocked=review.fallback_blocked,
        grant_specializations=[
            pl.describe_specialization(s) for s in state.skill_specializations or ()
        ],
        languages=[
            f"{pl.language_label(g.language)} ({pl.where(g.source, choice=False)})"
            for g in state.languages or ()
        ],
        primal_strength_options=[s.value for s in review.primal_strength_options],
        primal_strength=[s.value for s in state.primal_strength_skills or ()],
        base_armor_class_options=list(review.base_armor_class_options),
        base_armor_class=validation.base_armor_class_choice(state),
        heroic_inspiration=state.heroic_inspiration,
        heroic_inspiration_hidden_reroll=state.heroic_inspiration_hidden_reroll,
        heroic_inspiration_preference_offered=review.heroic_preference_offered,
        feat_preference_offers=list(review.feat_preference_offers),
        asks=[RpgHitPointAskDTO(**vars(a)) for a in review.asks],
        proposal=(
            None if proposal is None else RpgSheetRepairProposalDTO(**vars(proposal))
        ),
        correction_held=review.correction_held,
        advancement_available=not review.advancement_blockers,
        advancement_blockers=list(review.advancement_blockers),
        next_level_at=review.next_level_at,
        reached_level=review.reached_level,
        offers=[_offer(o) for o in review.offers],
        die_request=(
            None
            if review.die_request is None
            else RpgDieRequestDTO(**vars(review.die_request))
        ),
        level_gain=None if gain is None else RpgLevelGainDTO(**vars(gain)),
    )


def read_sheet_view(
    session_factory: sessionmaker[Session], story_id: UUID
) -> RpgSheetViewDTO:
    with session_factory() as session:
        require_rpg_story(session, story_id)
        try:
            review = rpg_sheet.review(session, story_id, now=now())
        except StateServiceError as exc:
            session.rollback()
            raise _refusal(exc) from exc
        # Resolving a binding may retain its override-set version (ADR-005d
        # Decision 9: the caller owns that commit).
        session.commit()
        return _view(review, review.proposal)


def run_sheet_repair(
    session_factory: sessionmaker[Session], story_id: UUID, body: RpgSheetRepairRequest
) -> RpgSheetViewDTO:
    """Preview or commit one repair in its own transaction."""
    with session_factory() as session:
        require_rpg_story(session, story_id)
        try:
            evidence = (
                None
                if body.hit_point_evidence is None
                else tuple(
                    HitPointGain(method=e.method, roll=e.roll)
                    for e in body.hit_point_evidence
                )
            )
            specialization = (
                None
                if body.specialization is None
                else _picks(body.specialization).specialization()
            )
        except ValidationError as exc:
            raise ApiErrorResponse(
                422,
                ApiErrorCode.VALIDATION_FAILED,
                "The sheet was not changed.",
                detail={"problems": "; ".join(e["msg"] for e in exc.errors())},
            ) from exc
        try:
            proposal = rpg_sheet.repair(
                session,
                story_id,
                evidence,
                expected_revision=body.expected_sheet_revision,
                confirm=body.confirm,
                now=now(),
                choose=tuple(body.choose),
                remove=tuple(body.remove),
                exchange=(
                    None
                    if body.exchange is None
                    else (
                        body.exchange.relinquish,
                        *body.exchange.chain,
                        body.exchange.replacement,
                    )
                ),
                specialization=specialization,
                level_order=(
                    None if body.level_order is None else tuple(body.level_order)
                ),
                savage_attacker_hidden_hit=body.savage_attacker_hidden_hit,
                alert_hidden_initiative=body.alert_hidden_initiative,
            )
            review = rpg_sheet.review(session, story_id, now=now())
        except StateServiceError as exc:
            session.rollback()
            raise _refusal(exc) from exc
        except Exception:
            session.rollback()
            raise
        session.commit()
        if body.confirm:
            # The proposal names every grant added, re-sourced or removed
            # (value and source), so a removal is never silent.
            # The 2b store keeps no before-image of a revised sheet. A held
            # correction changes none and is in ``rpg_sheet_corrections``.
            logger.info(
                "rpg sheet repair confirmed: story %s revision %s -> %s, %s",
                story_id,
                body.expected_sheet_revision,
                review.stored.revision,
                proposal,
            )
        return _view(review, proposal)


def run_sheet_advance(
    session_factory: sessionmaker[Session],
    story_id: UUID,
    body: RpgSheetAdvanceRequest,
    dice: DiceService | None = None,
) -> RpgSheetViewDTO:
    """Preview, request a player's die for, or gain one level in its own
    transaction. A server die is rolled only when confirming, inside that
    transaction, and returned only after the commit: a refusal or failure
    rolls back with it unseen, and a repeated request is stale."""
    with session_factory() as session:
        require_rpg_story(session, story_id)
        try:
            gain = rpg_sheet.advance(
                session,
                story_id,
                body.class_record_key,
                body.method,
                expected_revision=body.expected_sheet_revision,
                confirm=body.confirm,
                dice=dice or SystemRandomDiceService(),
                now=now(),
                roll=body.roll,
                weapon_mastery=tuple(body.weapon_mastery),
                picks=replace(
                    _picks(body.specialization),
                    subclass=body.subclass,
                    primal_knowledge=body.primal_knowledge,
                    relinquish=body.exchange.relinquish if body.exchange else None,
                    replacement=body.exchange.replacement if body.exchange else None,
                    chain=tuple(body.exchange.chain) if body.exchange else (),
                    primal_strength=tuple(body.primal_strength),
                    heroic_inspiration_hidden_reroll=(
                        body.heroic_inspiration_hidden_reroll
                    ),
                    heroic_warrior_hidden_turn=body.heroic_warrior_hidden_turn,
                    uncanny_metabolism_hidden_initiative=(
                        body.uncanny_metabolism_hidden_initiative
                    ),
                    tactical_mind_hidden_fail=body.tactical_mind_hidden_fail,
                    fighting_style=body.fighting_style,
                ),
                choose=tuple(body.choose),
            )
            review = rpg_sheet.review(session, story_id, now=now())
        except StateServiceError as exc:
            session.rollback()
            raise _refusal(exc) from exc
        except Exception:
            session.rollback()
            raise
        session.commit()
        return _view(review, None, gain)


def run_primal_preference(
    session_factory: sessionmaker[Session],
    story_id: UUID,
    body: RpgPrimalPreferenceRequest,
) -> RpgSheetViewDTO:
    """Set Primal Knowledge's standing hidden-check preference in its own
    transaction (#231 Owner ruling on hidden checks)."""
    with session_factory() as session:
        require_rpg_story(session, story_id)
        try:
            rpg_sheet.set_primal_strength(
                session,
                story_id,
                tuple(body.primal_strength),
                expected_revision=body.expected_sheet_revision,
                now=now(),
            )
            review = rpg_sheet.review(session, story_id, now=now())
        except StateServiceError as exc:
            session.rollback()
            raise _refusal(exc) from exc
        except Exception:
            session.rollback()
            raise
        session.commit()
        return _view(review, None)


def run_heroic_inspiration_preference(
    session_factory: sessionmaker[Session],
    story_id: UUID,
    body: RpgHeroicInspirationPreferenceRequest,
) -> RpgSheetViewDTO:
    """Set Heroic Inspiration's standing hidden-roll preference in its own
    transaction (#231, a GameMaster's award its acquisition)."""
    with session_factory() as session:
        require_rpg_story(session, story_id)
        try:
            rpg_sheet.set_heroic_inspiration_preference(
                session,
                story_id,
                body.heroic_inspiration_hidden_reroll,
                expected_revision=body.expected_sheet_revision,
                now=now(),
            )
            review = rpg_sheet.review(session, story_id, now=now())
        except StateServiceError as exc:
            session.rollback()
            raise _refusal(exc) from exc
        except Exception:
            session.rollback()
            raise
        session.commit()
        return _view(review, None)


def run_base_armor_class(
    session_factory: sessionmaker[Session],
    story_id: UUID,
    body: RpgBaseArmorClassRequest,
) -> RpgSheetViewDTO:
    """Record the character's base Armor Class choice (Only One Base AC) in
    its own transaction."""
    with session_factory() as session:
        require_rpg_story(session, story_id)
        try:
            rpg_sheet.set_base_armor_class(
                session,
                story_id,
                body.base_armor_class,
                expected_revision=body.expected_sheet_revision,
                now=now(),
            )
            review = rpg_sheet.review(session, story_id, now=now())
        except StateServiceError as exc:
            session.rollback()
            raise _refusal(exc) from exc
        except Exception:
            session.rollback()
            raise
        session.commit()
        return _view(review, None)


class RpgSheet:
    """The routes' view of the sheet revision owner, Story first so the
    remote ``ScopedSeam`` can check the caller's scope against it."""

    def __init__(
        self, session_factory: sessionmaker[Session], dice: DiceService | None = None
    ) -> None:
        self._factory = session_factory
        self._dice = dice

    def view(self, story_id: UUID) -> RpgSheetViewDTO:
        return read_sheet_view(self._factory, story_id)

    def repair(self, story_id: UUID, body: RpgSheetRepairRequest) -> RpgSheetViewDTO:
        return run_sheet_repair(self._factory, story_id, body)

    def advance(self, story_id: UUID, body: RpgSheetAdvanceRequest) -> RpgSheetViewDTO:
        return run_sheet_advance(self._factory, story_id, body, self._dice)

    def primal_preference(
        self, story_id: UUID, body: RpgPrimalPreferenceRequest
    ) -> RpgSheetViewDTO:
        return run_primal_preference(self._factory, story_id, body)

    def base_armor_class(
        self, story_id: UUID, body: RpgBaseArmorClassRequest
    ) -> RpgSheetViewDTO:
        return run_base_armor_class(self._factory, story_id, body)

    def heroic_inspiration_preference(
        self, story_id: UUID, body: RpgHeroicInspirationPreferenceRequest
    ) -> RpgSheetViewDTO:
        return run_heroic_inspiration_preference(self._factory, story_id, body)
