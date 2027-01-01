"""RPG product startup -- the setup owner of ADR-015c.

Owns pre-play progress: the code-owned world confirmation target, the
Sojourner's Rules Package selection, the reviewable character candidate and
the typed phase operations (Confirm world, select package, Accept character,
Complete setup). Persistent mechanical state stays with the CRD Issue 2b
character service (``dnd5e_state.service``); this module only calls it.

Setup progress lives in ``RpgNodeMetadata.setup`` on the story's anchor Node
(existing JSON carrier, versioned) and in ``RpgSessionState`` phase/status.
Callers own the transaction: setup Writer turns apply envelopes inside the
orchestrator's outer transaction; the routes commit an operation's session.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from functools import cache
from typing import Any, Literal
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from afterworlds.ingestion.mechanical.representation import RecordKind, Skill
from afterworlds.models.dnd5e_state import Dnd5eCharacterState, SpeedGrant
from afterworlds.models.enums import (
    RpgPlayStatus,
    RpgSetupPhase,
)
from afterworlds.models.node import (
    RpgCharacterCandidate,
    RpgConfigurationConfirmationTarget,
    RpgNodeMetadata,
    RpgSetupMetadata,
    RpgWorldConfirmationTarget,
)
from afterworlds.models.session import RpgSessionState
from afterworlds.persistence.crud.node import get_node, update_node
from afterworlds.persistence.crud.session_state import (
    get_rpg_session_state_by_story,
    update_rpg_session_state,
)
from afterworlds.persistence.orm.node import NodeORM
from afterworlds.persistence.orm.rules_package import RulesPackageORM
from afterworlds.persistence.orm.story import ArcORM, ChapterORM
from afterworlds.pipeline.rpg import (
    armor_class_legality,
    feat_legality,
    fighting_style,
    mastery_legality,
    order_roles,
    proficiency_legality,
    recovery,
    sheet_legality,
    starting_equipment,
    trait_legality,
)
from afterworlds.pipeline.rpg.advancement import (
    eligibility_failures,
    strength_refusal,
)
from afterworlds.pipeline.rpg.mastery_legality import Choice
from afterworlds.pipeline.rpg.setup_writer import (
    CharacterProposalResult,
    ConfigurationSummaryResult,
    RpgSetupEnvelope,
    WorldConfirmationResult,
)
from afterworlds.services.dnd5e_state import service as character_service
from afterworlds.services.dnd5e_state import store as character_store
from afterworlds.services.dnd5e_state.authority import (
    AuthorityIndex,
    authority_index,
    current_binding,
)
from afterworlds.services.dnd5e_state.errors import (
    BindingRefusedError,
    FailureCode,
    InvalidStateError,
    StateFailure,
    StateServiceError,
)
from afterworlds.services.dnd5e_state.validation import (
    BaseArmorClassChoice,
    alert_preference_offered,
    base_armor_class_of,
    character_readiness,
    heroic_inspiration_preference_offered,
    heroic_warrior_preference_offered,
    persistent_rage_preference_offered,
    primal_strength_options,
    relentless_endurance_preference_offered,
    savage_attacker_preference_offered,
    sneak_attack_preference_offered,
    tactical_mind_preference_offered,
    uncanny_metabolism_preference_offered,
    validate_character,
)

#: The rules systems this release can adjudicate (D20RulesSystemAdapter).
SUPPORTED_SYSTEMS = frozenset({"d20"})
_MAX_PROBLEMS = 40
#: Standing preferences the Sojourner sets on Accept, as the character gains
#: their features (#231): never taken from the GM's candidate.
PLAYER_PREFERENCES = (
    "primal_strength_skills",
    "persistent_rage_hidden_initiative",
    "heroic_inspiration_hidden_reroll",
    "relentless_endurance_hidden_drop",
    "heroic_warrior_hidden_turn",
    "sneak_attack_hidden_hit",
    "tactical_mind_hidden_fail",
    "uncanny_metabolism_hidden_initiative",
    "alert_hidden_initiative",
    "savage_attacker_hidden_hit",
)


class SetupConflictError(Exception):
    """Wrong phase, stale revision or changed authority: nothing changed."""


class SetupInvalidError(Exception):
    """The request or the candidate is not acceptable: nothing changed."""

    def __init__(self, message: str, problems: list[str] | None = None) -> None:
        super().__init__(message)
        self.problems = problems or []


@dataclass(frozen=True)
class PackageOption:
    package_uuid: UUID
    name: str
    system: str
    version: str


# ---------------------------------------------------------------------------
# Reads
# ---------------------------------------------------------------------------


def available_packages(session: Session, *, now: str) -> list[PackageOption]:
    """Supported, enabled, published packages whose binding resolves now.

    Quarantined, unsupported, unpublished or unresolvable packages are never
    offered (CRD Issue 21 RPG startup contract, point 2).
    """
    rows = session.scalars(
        select(RulesPackageORM)
        .where(
            RulesPackageORM.is_enabled.is_(True),
            RulesPackageORM.publication_status == "published",
            RulesPackageORM.system.in_(sorted(SUPPORTED_SYSTEMS)),
        )
        .order_by(RulesPackageORM.name, RulesPackageORM.rules_package_id)
    ).all()
    out: list[PackageOption] = []
    for row in rows:
        try:
            current_binding(session, UUID(row.rules_package_id), now=now)
        except Exception:  # noqa: BLE001 -- refused authority is simply not offered
            continue
        out.append(
            PackageOption(UUID(row.rules_package_id), row.name, row.system, row.version)
        )
    return out


def anchor_node_id(session: Session, story_id: UUID) -> UUID | None:
    found = session.execute(
        select(NodeORM.node_id)
        .join(ChapterORM, NodeORM.chapter_id == ChapterORM.chapter_id)
        .join(ArcORM, ChapterORM.arc_id == ArcORM.arc_id)
        .where(ArcORM.story_id == str(story_id))
        .limit(1)
    ).first()
    return UUID(found[0]) if found is not None else None


def load_setup(session: Session, node_id: UUID | None) -> RpgSetupMetadata:
    node = get_node(session, node_id) if node_id is not None else None
    metadata = node.mode_metadata if node is not None else None
    if isinstance(metadata, RpgNodeMetadata) and metadata.setup is not None:
        return metadata.setup
    return RpgSetupMetadata()


def _save_setup(session: Session, node_id: UUID, setup: RpgSetupMetadata) -> None:
    node = get_node(session, node_id)
    if node is None:
        raise SetupConflictError(f"anchor node {node_id} not found")
    metadata = node.mode_metadata
    if not isinstance(metadata, RpgNodeMetadata):
        metadata = RpgNodeMetadata()
    node.mode_metadata = metadata.model_copy(update={"setup": setup})
    if update_node(session, node) is None:
        raise SetupConflictError(f"anchor node {node_id} could not be updated")


def hero(state: RpgSessionState) -> str:
    """The recipient code stamps on a GameMaster's setup grant: this story's
    own character sheet (#231 M2)."""
    return f"character:{state.character_sheet_id}"


def _state(session: Session, story_id: UUID) -> RpgSessionState:
    state = get_rpg_session_state_by_story(session, story_id)
    if state is None:
        raise SetupInvalidError(f"no RPG session state for story {story_id}")
    return state


# ---------------------------------------------------------------------------
# Candidate validation
# ---------------------------------------------------------------------------


def validate_candidate(
    session: Session,
    package_uuid: UUID | None,
    proposal: dict[str, Any],
    unresolved: list[str],
    *,
    now: str,
    gm_led: bool = False,
    equipment: dict[str, Any] | None = None,
    grants: list[dict[str, Any]] | None = None,
    recipient: str = "",
) -> tuple[dict[str, Any] | None, list[str]]:
    """``(binding, problems)`` for an untrusted character proposal.

    Problems name the unselected package, refused authority, schema errors,
    identity/choice failures and missing applicable families. Empty means the
    recorded inputs are complete and well formed for the binding -- not that
    every build choice is legal or every mechanic executable.
    """
    binding, problems, _ = _judge(
        session,
        package_uuid,
        proposal,
        unresolved,
        now=now,
        gm_led=gm_led,
        equipment=equipment,
        grants=grants,
        recipient=recipient,
    )
    return binding, problems


def _judge(
    session: Session,
    package_uuid: UUID | None,
    proposal: dict[str, Any],
    unresolved: list[str],
    *,
    now: str,
    gm_led: bool = False,
    equipment: dict[str, Any] | None = None,
    grants: list[dict[str, Any]] | None = None,
    recipient: str = "",
) -> tuple[dict[str, Any] | None, list[str], list[str]]:
    """:func:`validate_candidate` and the candidate's notes: what the
    Sojourner should see before accepting that does not block it (a choice
    repeating a proficiency another source gives, Owner Decision A).

    *gm_led*: a build made with the GM (``rpg_setup_writer.md`` v5-v6), whose
    ability-generation method is asked for, never inferred. A completed
    sheet, a companion's bind and a stored sheet may state none (#231 M2).
    Likewise its *equipment* (:mod:`.starting_equipment`), where typed; any
    stated is judged, as are the GameMaster's *grants* to *recipient*."""
    problems = [f"unresolved: {note}" for note in unresolved]
    if package_uuid is None:
        return None, [*problems, "select a supported Rules Package first"], []
    try:
        binding = current_binding(session, package_uuid, now=now)
    except BindingRefusedError as exc:
        return None, [*problems, f"rules authority unavailable: {exc}"], []
    try:
        state = Dnd5eCharacterState.model_validate(proposal)
    except ValidationError as exc:
        for error in exc.errors()[:_MAX_PROBLEMS]:
            where = ".".join(str(p) for p in error["loc"]) or "character"
            problems.append(f"invalid at {where}: {error['msg']}")
        return binding.model_dump(mode="json"), problems, []
    problems += [
        f"{field}: the Sojourner sets this preference on Accept; leave it out"
        for field in PLAYER_PREFERENCES
        if getattr(state, field) is not None
    ]
    if gm_led and state.ability_scores is not None and not state.ability_score_method:
        problems.append(
            "ability_score_method: ask the Sojourner which method generated "
            "these ability scores (the Standard Array, Point Cost, or scores "
            "they rolled) and record their answer; it is never inferred"
        )
    index = authority_index(session, binding, now=now)
    extra, _ = starting_equipment.grants(index, grants, recipient)
    standard = starting_equipment.judge(
        index, state, equipment, ask=gm_led, extra_gp=int(extra.funds_gp or 0)
    )
    problems += [
        *extra.problems,
        *standard.problems,
        *starting_equipment.worn_together(standard, extra),
    ]
    failures = validate_character(index, state) + character_readiness(index, state)
    if sheet_legality.hit_point_rules(index) is not None:
        # CRD Issue 15d AC2. A binding that states no Hit Point rule cannot
        # judge the maximum: creation under it stays as it was, unvalidated.
        failures += sheet_legality.hit_point_failures(index, state)
    elif state.hit_point_gains is not None:
        # Evidence is final once stored, so none is stored unjudged.
        problems.append(
            "hit_point_gains: this Rules Package states no Hit Point rule "
            "to check the evidence against; leave it out"
        )
    # CRD Issue 15d AC2: the proficiencies and training the character's
    # sources state, each with its source; nothing invented, nothing omitted,
    # every choice made (a binding that types none is not judged).
    failures += proficiency_legality.grant_failures(index, state)
    # The recorded base AC: the ordinary one or a gained, typed alternative.
    failures += armor_class_legality.failures(index, state)
    # Recorded Speeds and damage responses: standing grants of held sources.
    failures += trait_legality.failures(index, state)
    # Hit Point Dice and creature type; a subclass and each class entered.
    failures += sheet_legality.derived_failures(index, state)
    failures += eligibility_failures(index, state)
    # The Order role the Sojourner chose and the class cantrips (#231).
    failures += order_role_failures(index, state)
    # Each Weapon Mastery recorded: its kinds admitted and counted. One still
    # to choose does not block: a proposal cannot state the choice's schema,
    # so the Sojourner makes it on the sheet after setup (a note says so).
    mastery = mastery_legality.failures(index, state)
    failures += tuple(f for f in mastery if f.code is not FailureCode.MISSING_STATE)
    # Each gained Fighting Style's feat or option, likewise (#231).
    styles = fighting_style.failures(index, state)
    failures += tuple(f for f in styles if f.code is not FailureCode.MISSING_STATE)
    # Base scores, increases, feats (invented, or a background's omitted) and
    # starting XP (#231 AC2); one not established is noted.
    built = feat_legality.failures(index, state)
    failures += feat_legality.blocking(index, state)
    failures += feat_legality.starting_xp_failures(index, state)
    # A feat or an increase still to choose would leave the maximum and every
    # roll judged without it, so Accept waits for it. A feat or a
    # background's increase is a plain entry the proposal states; a feat's
    # own increase cites a ChoiceRecord a proposal cannot state, so the
    # Sojourner picks it on the setup screen (:func:`feat_increase_offers`).
    asked = list(feat_legality.choices(index, state))
    screen = _screen_increases(state, asked)
    failures += tuple(
        StateFailure(
            FailureCode.MISSING_STATE,
            "feats" if c.kind == "feat" else "ability_adjustments",
            f"{c.source} leaves the Sojourner to choose the {c.kind} ("
            + "; ".join(o.label for o in c.options)
            + (
                "): the Sojourner picks it on the setup screen; leave it out of"
                " the proposal"
                if c in screen
                else f"): ask, and record their pick in the proposal citing {c.source}"
            ),
        )
        for c in asked
    )
    problems += [str(f) for f in failures[:_MAX_PROBLEMS]]
    notes = list(proficiency_legality.overlap_notes(index, state))
    notes += [
        f"{f.detail}; the Sojourner chooses them on the character sheet after setup"
        for f in (*mastery, *styles, *built)
        if f.code is FailureCode.MISSING_STATE
        and not any(f.detail.startswith(f"{c.source} ") for c in asked)
    ]
    notes += [
        f"{f.detail} (not established, so not checked here)"
        for f in built
        if f.code is FailureCode.MISSING_AUTHORITY
    ]
    return binding.model_dump(mode="json"), problems, notes


#: The setup screen's key for option *i* of the one feat increase offered.
FEAT_INCREASE = "feat-increase-"


def _screen_increases(
    state: Dnd5eCharacterState, choices: list[Choice]
) -> list[Choice]:
    """A held feat's open increases (not the background's, nor a feat)."""
    background = state.background.record_key if state.background else None
    return [
        c
        for c in choices
        if c.kind != "feat" and not c.source.startswith(f"{background}/")
    ]


def _feat_increase(index: AuthorityIndex, state: Dnd5eCharacterState) -> Choice | None:
    """The first open feat increase, with its full repair keys: offered one at
    a time, since each pick mints the choice id the next is judged against."""
    found = _screen_increases(state, list(feat_legality.choices(index, state)))
    return found[0] if found else None


def feat_increase_offers(
    session: Session,
    package_uuid: UUID | None,
    proposal: dict[str, Any],
    *,
    now: str,
) -> tuple[Choice, ...]:
    """The one open feat increase the Sojourner picks on the setup screen
    (an Ability Score Improvement at a higher-level start), its options keyed
    ``feat-increase-<i>`` by position (``choose_origin`` recomputes them on
    the same displayed candidate); empty when none, and when the proposal or
    its binding cannot be read."""
    if package_uuid is None:
        return ()
    try:
        binding = current_binding(session, package_uuid, now=now)
        state = Dnd5eCharacterState.model_validate(proposal)
    except (BindingRefusedError, ValidationError):
        return ()
    offer = _feat_increase(authority_index(session, binding, now=now), state)
    if offer is None:
        return ()
    return (
        replace(
            offer,
            options=tuple(
                replace(o, key=f"{FEAT_INCREASE}{i}")
                for i, o in enumerate(offer.options)
            ),
        ),
    )


def order_role_failures(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> tuple[StateFailure, ...]:
    """CRD Issue 15d (#231): the Divine/Primal Order role and the class
    cantrips, as :mod:`.order_roles` judges them for setup and the sheet."""
    return order_roles.failures(index, state)


def preference_offers(
    session: Session,
    package_uuid: UUID | None,
    proposal: dict[str, Any],
    *,
    now: str,
) -> tuple[tuple[Skill, ...], bool, bool, bool, bool]:
    """The standing preferences *proposal*'s features are gained with (#231):
    Primal Knowledge's skills that may use Strength in hidden checks, then
    whether each hidden-roll preference is offered: Persistent Rage's
    hidden Initiative, Heroic Inspiration's reroll (Resourceful or Heroic
    Warrior), Relentless Endurance's hidden drop and Heroic Warrior's hidden
    turn. None when the proposal or its binding cannot be read (its problems
    say why)."""
    if package_uuid is None:
        return (), False, False, False, False
    try:
        binding = current_binding(session, package_uuid, now=now)
        state = Dnd5eCharacterState.model_validate(proposal)
    except (BindingRefusedError, ValidationError):
        return (), False, False, False, False
    index = authority_index(session, binding, now=now)
    return (
        primal_strength_options(index, state),
        persistent_rage_preference_offered(index, state),
        heroic_inspiration_preference_offered(index, state),
        relentless_endurance_preference_offered(index, state),
        heroic_warrior_preference_offered(index, state),
    )


def sneak_attack_offered(
    session: Session,
    package_uuid: UUID | None,
    proposal: dict[str, Any],
    *,
    now: str,
) -> bool:
    """Whether *proposal* gains Sneak Attack typed, so its hidden-hit
    preference is offered at setup (#231 M2 R-SA-1; Rogue 1 is creation)."""
    if package_uuid is None:
        return False
    try:
        binding = current_binding(session, package_uuid, now=now)
        state = Dnd5eCharacterState.model_validate(proposal)
    except (BindingRefusedError, ValidationError):
        return False
    index = authority_index(session, binding, now=now)
    return sneak_attack_preference_offered(index, state)


def metabolism_offered(
    session: Session,
    package_uuid: UUID | None,
    proposal: dict[str, Any],
    *,
    now: str,
) -> bool:
    """Whether *proposal* gains Uncanny Metabolism typed, so its
    hidden-Initiative preference is offered at setup (#231 M2; a Monk 2+
    start)."""
    if package_uuid is None:
        return False
    try:
        binding = current_binding(session, package_uuid, now=now)
        state = Dnd5eCharacterState.model_validate(proposal)
    except (BindingRefusedError, ValidationError):
        return False
    index = authority_index(session, binding, now=now)
    return uncanny_metabolism_preference_offered(index, state)


def tactical_offered(
    session: Session,
    package_uuid: UUID | None,
    proposal: dict[str, Any],
    *,
    now: str,
) -> bool:
    """Whether *proposal* gains Tactical Mind typed, so its hidden
    failed-check preference is offered at setup (#231 M2; a Fighter 2+
    start)."""
    if package_uuid is None:
        return False
    try:
        binding = current_binding(session, package_uuid, now=now)
        state = Dnd5eCharacterState.model_validate(proposal)
    except (BindingRefusedError, ValidationError):
        return False
    index = authority_index(session, binding, now=now)
    return tactical_mind_preference_offered(index, state)


def alert_offered(
    session: Session,
    package_uuid: UUID | None,
    proposal: dict[str, Any],
    *,
    now: str,
) -> bool:
    """Whether *proposal* holds Alert with its Initiative rules typed, so its
    hidden-Initiative swap preference is offered at setup (#231 M2)."""
    if package_uuid is None:
        return False
    try:
        binding = current_binding(session, package_uuid, now=now)
        state = Dnd5eCharacterState.model_validate(proposal)
    except (BindingRefusedError, ValidationError):
        return False
    index = authority_index(session, binding, now=now)
    return alert_preference_offered(index, state)


def savage_offered(
    session: Session,
    package_uuid: UUID | None,
    proposal: dict[str, Any],
    *,
    now: str,
) -> bool:
    """Whether *proposal* holds Savage Attacker typed (a Soldier's or a
    Human's Origin feat), so its hidden-hit preference is offered at setup
    (#231 M2)."""
    if package_uuid is None:
        return False
    try:
        binding = current_binding(session, package_uuid, now=now)
        state = Dnd5eCharacterState.model_validate(proposal)
    except (BindingRefusedError, ValidationError):
        return False
    index = authority_index(session, binding, now=now)
    return savage_attacker_preference_offered(index, state)


def base_armor_class_offers(
    session: Session,
    package_uuid: UUID | None,
    proposal: dict[str, Any],
    *,
    now: str,
) -> tuple[BaseArmorClassChoice, ...]:
    """The base AC calculations the Sojourner chooses between on Accept
    (Only One Base AC: the player's choice), when they give different
    results (:func:`armor_class_legality.setup_choices`); empty otherwise, and
    when the proposal or its binding cannot be read."""
    if package_uuid is None:
        return ()
    try:
        binding = current_binding(session, package_uuid, now=now)
        state = Dnd5eCharacterState.model_validate(proposal)
    except (BindingRefusedError, ValidationError):
        return ()
    index = authority_index(session, binding, now=now)
    return armor_class_legality.setup_choices(index, state)


# ---------------------------------------------------------------------------
# Setup Writer turns (inside the orchestrator's transaction)
# ---------------------------------------------------------------------------


def apply_envelope(
    session: Session,
    story_id: UUID,
    node_id: UUID,
    phase: RpgSetupPhase,
    turn_id: UUID,
    envelope: RpgSetupEnvelope,
    *,
    now: str,
    state: RpgSessionState | None = None,
) -> None:
    """Record what a delivered setup turn proposed, with that turn.

    *state* is the session state the turn already resolved, when it has one.
    """
    setup = load_setup(session, node_id)
    result = envelope.result
    if phase is RpgSetupPhase.WORLD_SETUP:
        revision = setup.world_revision + 1
        setup = setup.model_copy(
            update={
                "world_revision": revision,
                # Any new world exchange supersedes an outstanding target.
                "world_target": (
                    RpgWorldConfirmationTarget(
                        turn_id=turn_id,
                        world_revision=revision,
                        understanding=result.understanding,
                    )
                    if isinstance(result, WorldConfirmationResult)
                    else None
                ),
            }
        )
    elif phase is RpgSetupPhase.CHARACTER_CREATION and isinstance(
        result, CharacterProposalResult
    ):
        recipient = hero(state or _state(session, story_id))
        # The grants as stated, each stamped with its recipient by code: the
        # evidence the Sojourner sees before Accept and that Accept creates.
        grants = [
            (
                {**g, "recipient": g.get("recipient", recipient)}
                if isinstance(g, dict)
                # A malformed entry is kept as stated, so it is refused by name.
                else g
            )
            for g in result.gamemaster_grants or ()
        ] or None
        binding, problems, notes = _judge(
            session,
            setup.selected_package_uuid,
            result.character,
            result.unresolved,
            now=now,
            gm_led=result.path == "gm_led",
            equipment=result.starting_equipment,
            grants=grants,
            recipient=recipient,
        )
        revision = setup.candidate_revision + 1
        setup = setup.model_copy(
            update={
                "candidate_revision": revision,
                "candidate": RpgCharacterCandidate(
                    revision=revision,
                    turn_id=turn_id,
                    path=result.path,
                    proposal=result.character,
                    unresolved=result.unresolved,
                    problems=problems,
                    notes=notes,
                    binding=binding,
                    starting_equipment=result.starting_equipment,
                    gamemaster_grants=grants,
                ),
            }
        )
    elif phase is RpgSetupPhase.PLAY_CONFIGURATION:
        # The GM's summary binds Complete setup to exactly the configuration
        # it presented; a clarification leaves nothing to confirm.
        current = state or _state(session, story_id)
        setup = setup.model_copy(
            update={
                "configuration_target": (
                    RpgConfigurationConfirmationTarget(
                        turn_id=turn_id,
                        configuration_revision=setup.configuration_revision,
                        configuration=configuration_snapshot(current),
                        summary=envelope.gm_text,
                    )
                    if isinstance(result, ConfigurationSummaryResult)
                    else None
                )
            }
        )
    else:
        return
    _save_setup(session, node_id, setup)


def configuration_snapshot(state: RpgSessionState) -> dict[str, Any]:
    """The confirmable play configuration of *state*, JSON-shaped."""
    return {
        "dice_handling": state.dice_handling.value,
        "gm_cheating": state.gm_cheating,
        "tone": state.tone.value,
        "session_type": state.session_type.value,
        "genre_flavor": state.genre_flavor,
        "house_rules": state.house_rules,
        "acceptable_content": state.acceptable_content,
    }


def configuration_revision(session: Session, story_id: UUID) -> int:
    """The setup configuration revision an edit must name (ADR-015c)."""
    return load_setup(session, anchor_node_id(session, story_id)).configuration_revision


def configuration_changed(session: Session, story_id: UUID) -> None:
    """A configuration edit during setup invalidates any outstanding GM
    summary: Complete setup must confirm what was actually presented."""
    node_id = anchor_node_id(session, story_id)
    if node_id is None:
        return
    setup = load_setup(session, node_id)
    _save_setup(
        session,
        node_id,
        setup.model_copy(
            update={
                "configuration_revision": setup.configuration_revision + 1,
                "configuration_target": None,
            }
        ),
    )


@cache
def _character_schema() -> str:
    """The sheet schema the GM proposes against: without the player's own
    preferences, which Accept takes from the Sojourner."""
    schema = Dnd5eCharacterState.model_json_schema()
    for field in PLAYER_PREFERENCES:
        del schema["properties"][field]
    return json.dumps(schema, separators=(",", ":"), sort_keys=True)


def render_setup_block(
    session: Session,
    story_id: UUID,
    node_id: UUID,
    *,
    now: str,
    state: RpgSessionState | None = None,
) -> tuple[RpgSetupPhase, str]:
    """The phase and the ``[RPG Setup]`` volatile block a setup turn renders.

    *state* is the session state the turn already resolved, when it has one.
    """
    state = state or _state(session, story_id)
    setup = load_setup(session, node_id)
    lines = ["[RPG Setup]", f"phase: {state.setup_phase.value}"]
    if state.setup_phase is RpgSetupPhase.WORLD_SETUP and setup.world_target:
        lines.append(
            f"outstanding_world_understanding: {setup.world_target.understanding}"
        )
    if state.setup_phase is RpgSetupPhase.CHARACTER_CREATION:
        options = {o.package_uuid: o for o in available_packages(session, now=now)}
        chosen = (
            options.get(setup.selected_package_uuid)
            if setup.selected_package_uuid
            else None
        )
        if chosen is None:
            lines.append("rules_package: not selected yet (the Sojourner selects it)")
        else:
            lines.append(
                f"rules_package: {chosen.name} ({chosen.system} {chosen.version})"
            )
            binding = current_binding(session, chosen.package_uuid, now=now)
            index = authority_index(session, binding, now=now)
            for kind, label in (
                (RecordKind.SPECIES, "species"),
                (RecordKind.BACKGROUND, "backgrounds"),
                (RecordKind.CLASS, "classes"),
            ):
                keys = sorted(k for k, r in index.records.items() if r.kind is kind)
                lines.append(f"{label}: {', '.join(keys)}")
            lines.append(f"character_schema: {_character_schema()}")
        if setup.candidate is not None:
            lines.append(f"current_candidate_revision: {setup.candidate.revision}")
            lines += [f"candidate_problem: {p}" for p in setup.candidate.problems]
            lines += [f"candidate_note: {n}" for n in setup.candidate.notes]
            # The choices as recorded (the Sojourner's own picks included),
            # for a later proposal to keep verbatim (#231 AC2); a feat
            # increase picked on the screen (a feat citing a choice id) also
            # lives in feats and ability_adjustments.
            proposal = setup.candidate.proposal
            picked = any(f.get("choice_ids") for f in proposal.get("feats") or ())
            for field in ("choices", *(("feats", "ability_adjustments") * picked)):
                if recorded := proposal.get(field):
                    lines.append(
                        f"candidate_{field}: "
                        + json.dumps(recorded, separators=(",", ":"), sort_keys=True)
                    )
            for field in ("starting_equipment", "gamemaster_grants"):
                if (recorded := getattr(setup.candidate, field)) is not None:
                    lines.append(
                        f"candidate_{field}: "
                        + json.dumps(recorded, separators=(",", ":"), sort_keys=True)
                    )
            # The typed options of the candidate's initial class and
            # background, for the GM to ask about (#231 M2); never inferred.
            if chosen is not None:
                try:
                    parsed = Dnd5eCharacterState.model_validate(proposal)
                except ValidationError:
                    parsed = None
                if parsed is not None:
                    lines += [
                        f"starting_equipment_options: {line}"
                        for line in starting_equipment.describe(index, parsed)
                    ]
    if state.setup_phase is RpgSetupPhase.PLAY_CONFIGURATION:
        lines += [
            f"session_type: {state.session_type.value}",
            f"tone: {state.tone.value}",
            f"dice_handling: {state.dice_handling.value}",
            f"gm_cheating: {'on' if state.gm_cheating else 'off'}",
            f"house_rules: {state.house_rules or 'none'}",
            f"acceptable_content: {state.acceptable_content or 'not stated'}",
        ]
    return state.setup_phase, "\n".join(lines)


# ---------------------------------------------------------------------------
# Typed phase operations (no provider call, no settlement)
# ---------------------------------------------------------------------------


def _require_node(session: Session, story_id: UUID) -> UUID:
    node_id = anchor_node_id(session, story_id)
    if node_id is None:
        raise SetupConflictError("this story has no setup exchange yet")
    return node_id


def confirm_world(
    session: Session, story_id: UUID, expected_world_revision: int
) -> None:
    state = _state(session, story_id)
    if state.setup_phase is not RpgSetupPhase.WORLD_SETUP:
        return  # already confirmed: a repeat returns the current state
    setup = load_setup(session, _require_node(session, story_id))
    target = setup.world_target
    if (
        target is None
        or target.world_revision != expected_world_revision
        or setup.world_revision != expected_world_revision
    ):
        raise SetupConflictError(
            "the world understanding changed or awaits clarification; review the"
            " latest GM response before confirming"
        )
    update_rpg_session_state(
        session,
        state.model_copy(update={"setup_phase": RpgSetupPhase.CHARACTER_CREATION}),
    )


def select_package(
    session: Session, story_id: UUID, package_uuid: UUID, *, now: str
) -> None:
    state = _state(session, story_id)
    if state.setup_phase is not RpgSetupPhase.CHARACTER_CREATION:
        raise SetupConflictError(
            f"a Rules Package is chosen during character creation, not"
            f" {state.setup_phase.value}"
        )
    if package_uuid not in {
        o.package_uuid for o in available_packages(session, now=now)
    }:
        raise SetupInvalidError(
            "that Rules Package is not an available, supported, published package"
        )
    node_id = _require_node(session, story_id)
    setup = load_setup(session, node_id)
    if setup.selected_package_uuid == package_uuid:
        return
    update: dict[str, Any] = {"selected_package_uuid": package_uuid}
    if setup.candidate is not None:
        # The displayed candidate is revalidated under the new authority.
        binding, problems, notes = _judge(
            session,
            package_uuid,
            setup.candidate.proposal,
            setup.candidate.unresolved,
            now=now,
            gm_led=setup.candidate.path == "gm_led",
            equipment=setup.candidate.starting_equipment,
            grants=setup.candidate.gamemaster_grants,
            recipient=hero(state),
        )
        revision = setup.candidate_revision + 1
        update["candidate_revision"] = revision
        update["candidate"] = setup.candidate.model_copy(
            update={
                "revision": revision,
                "binding": binding,
                "problems": problems,
                "notes": notes,
            }
        )
    _save_setup(session, node_id, setup.model_copy(update=update))


def origin_choice_offers(
    session: Session,
    package_uuid: UUID | None,
    proposal: dict[str, Any],
    *,
    now: str,
) -> tuple[trait_legality.OriginChoice, ...]:
    """The origin choices the candidate leaves unmade that decide one of its
    typed Speeds or resistances (Draconic Ancestry, Elven Lineage, Fiendish
    Legacy), for the Sojourner to make; empty when none, and when the
    proposal or its binding cannot be read."""
    if package_uuid is None:
        return ()
    try:
        binding = current_binding(session, package_uuid, now=now)
        state = Dnd5eCharacterState.model_validate(proposal)
    except (BindingRefusedError, ValidationError):
        return ()
    return trait_legality.origin_choices(
        authority_index(session, binding, now=now), state
    )


def _traits(state: Dnd5eCharacterState) -> list[trait_legality.Trait]:
    return [g for name in trait_legality.FIELDS for g in getattr(state, name) or ()]


def choose_origin(
    session: Session,
    story_id: UUID,
    expected_candidate_revision: int,
    picks: tuple[str, ...],
    *,
    now: str,
) -> None:
    """Record the Sojourner's own origin picks (keys of
    :func:`origin_choice_offers`) and at most one feat increase (a key of
    :func:`feat_increase_offers`) on the displayed candidate, as a new
    candidate revision the Sojourner reviews before Accept (#231 AC2). The
    result is judged afresh: a maximum the increase makes wrong is a
    problem for the GM's next proposal, never adjusted here.

    Only what the pick decides changes: the choice, the grants it now
    determines, and a species entry it makes wrong (the sheet repair's
    rule, :func:`.trait_legality.chosen`); each is listed in the candidate's
    notes. Nothing else the GM omitted is filled in. A pick not offered,
    two for one choice, a stale revision or moved authority changes
    nothing."""
    state = _state(session, story_id)
    if state.setup_phase is not RpgSetupPhase.CHARACTER_CREATION:
        raise SetupConflictError(
            f"an origin choice is made during character creation, not"
            f" {state.setup_phase.value}"
        )
    node_id = _require_node(session, story_id)
    setup = load_setup(session, node_id)
    candidate = setup.candidate
    if candidate is None or candidate.revision != expected_candidate_revision:
        raise SetupConflictError(
            "the character candidate changed; review the latest candidate first"
        )
    if setup.selected_package_uuid is None:
        raise SetupInvalidError("select a supported Rules Package first")
    if not picks:
        raise SetupInvalidError("choose one of the offered values")
    try:
        binding = current_binding(session, setup.selected_package_uuid, now=now)
        proposed = Dnd5eCharacterState.model_validate(candidate.proposal)
    except BindingRefusedError as exc:
        raise SetupConflictError(f"rules authority unavailable: {exc}") from exc
    except ValidationError as exc:
        raise SetupInvalidError("the candidate is not a readable sheet") from exc
    if binding.model_dump(mode="json") != candidate.binding:
        raise SetupConflictError(
            "the Rules Package authority changed since this candidate was shown"
        )
    index = authority_index(session, binding, now=now)
    # A held feat's increase (:func:`feat_increase_offers`): its short key is
    # resolved against exactly the option list this candidate offers, then
    # recorded by the sheet's own repair (choice id, schema id, citation).
    increase = [p for p in picks if p.startswith(FEAT_INCREASE)]
    origins = tuple(p for p in picks if not p.startswith(FEAT_INCREASE))
    if len(set(picks)) != len(picks) or len(increase) > 1:
        raise SetupInvalidError("choose one value for each choice, once")
    raised: tuple[str, ...] = ()
    if increase:
        offer = _feat_increase(index, proposed)
        keys = {
            f"{FEAT_INCREASE}{i}": o.key
            for i, o in enumerate(offer.options if offer else ())
        }
        if increase[0] not in keys:
            raise SetupInvalidError(
                "that is not an ability score increase offered for this candidate"
            )
        try:
            proposed, raised = feat_legality.edited(
                index, proposed, (keys[increase[0]],), ()
            )
        except InvalidStateError as exc:
            raise SetupInvalidError(
                "that is not an ability score increase offered for this candidate",
                [str(f) for f in exc.failures],
            ) from exc
    try:
        picked, changes = trait_legality.chosen(index, proposed, origins)
    except InvalidStateError as exc:
        raise SetupInvalidError(
            "that is not an origin choice offered for this candidate",
            [str(f) for f in exc.failures],
        ) from exc
    # Add only the grants the pick determines: what was already omitted
    # stays the GM's to propose (it is listed among the problems).
    omitted = set(
        map(trait_legality.key, _traits(trait_legality.repaired(index, proposed)[0]))
    )
    recorded = set(map(trait_legality.key, _traits(picked)))
    added = [
        g
        for g in _traits(trait_legality.repaired(index, picked)[0])
        if trait_legality.key(g) not in recorded | omitted
    ]
    fields = {name: list(getattr(picked, name) or ()) for name in trait_legality.FIELDS}
    for grant in added:
        fields[
            "speeds" if isinstance(grant, SpeedGrant) else "damage_responses"
        ].append(grant)
    result = picked.model_copy(update={k: tuple(v) for k, v in fields.items()})
    changes = raised + changes
    changes += tuple(f"{trait_legality.describe(g)} added" for g in added)
    proposal = result.model_dump(mode="json")
    judged, problems, notes = _judge(
        session,
        setup.selected_package_uuid,
        proposal,
        candidate.unresolved,
        now=now,
        gm_led=candidate.path == "gm_led",
        equipment=candidate.starting_equipment,
        grants=candidate.gamemaster_grants,
        recipient=hero(state),
    )
    revision = setup.candidate_revision + 1
    _save_setup(
        session,
        node_id,
        setup.model_copy(
            update={
                "candidate_revision": revision,
                "candidate": candidate.model_copy(
                    update={
                        "revision": revision,
                        "proposal": proposal,
                        "problems": problems,
                        "notes": [f"Chosen by the Sojourner: {c}" for c in changes]
                        + notes,
                        "binding": judged,
                    }
                ),
            }
        ),
    )


def accept_character(
    session: Session,
    story_id: UUID,
    expected_candidate_revision: int,
    *,
    now: str,
    primal_strength: tuple[str, ...] = (),
    persistent_rage_hidden_initiative: Literal["regain_expended_uses"] | None = None,
    base_armor_class: BaseArmorClassChoice | None = None,
    heroic_inspiration_hidden_reroll: Literal["reroll_natural_1"] | None = None,
    relentless_endurance_hidden_drop: Literal["use"] | None = None,
    heroic_warrior_hidden_turn: Literal["decline"] | None = None,
    sneak_attack_hidden_hit: Literal["apply"] | None = None,
    uncanny_metabolism_hidden_initiative: Literal["use"] | None = None,
    alert_hidden_initiative: Literal["take_higher"] | None = None,
    savage_attacker_hidden_hit: Literal["use"] | None = None,
    tactical_mind_hidden_fail: Literal["spend"] | None = None,
) -> None:
    """Record the displayed candidate as the story's character, with the
    Sojourner's standing preferences for the features it gains (#231):
    *primal_strength* (skill values of the offered Primal Knowledge skills)
    *persistent_rage_hidden_initiative* (absent: saved for later) and
    *heroic_inspiration_hidden_reroll* (absent: saved; kept across Long
    Rests), *relentless_endurance_hidden_drop* (absent: saved) and
    *heroic_warrior_hidden_turn* (absent: gained), and,
    where the candidate's base AC calculations differ, the Sojourner's own
    *base_armor_class* (CRD Issue 15d AC2: required then, and it replaces any
    the GM's candidate recorded; refused where nothing is offered). A
    repeat after acceptance changes nothing; the preferences are set once,
    here."""
    from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
    from afterworlds.services.dnd5e_state.turn import load_turn_character

    state = _state(session, story_id)
    if state.setup_phase in (
        RpgSetupPhase.PLAY_CONFIGURATION,
        RpgSetupPhase.COMPLETE,
    ) and character_store.get_character(session, state.character_sheet_id):
        return  # already accepted: a repeat returns the current state
    if state.setup_phase is not RpgSetupPhase.CHARACTER_CREATION:
        raise SetupConflictError(
            f"a character is accepted during character creation, not"
            f" {state.setup_phase.value}"
        )
    setup = load_setup(session, _require_node(session, story_id))
    candidate = setup.candidate
    if candidate is None or candidate.revision != expected_candidate_revision:
        raise SetupConflictError(
            "the character candidate changed; review the latest candidate first"
        )
    # The displayed candidate was validated under its recorded binding; if
    # the package's exact binding moved, the Sojourner must review again.
    if setup.selected_package_uuid is not None and candidate.binding is not None:
        try:
            moved = (
                current_binding(
                    session, setup.selected_package_uuid, now=now
                ).model_dump(mode="json")
                != candidate.binding
            )
        except BindingRefusedError as exc:
            raise SetupConflictError(f"rules authority unavailable: {exc}") from exc
        if moved:
            raise SetupConflictError(
                "the Rules Package authority changed since this candidate was shown"
            )
    binding, problems = validate_candidate(
        session,
        setup.selected_package_uuid,
        candidate.proposal,
        candidate.unresolved,
        now=now,
        gm_led=candidate.path == "gm_led",
        equipment=candidate.starting_equipment,
        grants=candidate.gamemaster_grants,
        recipient=hero(state),
    )
    if binding != candidate.binding:
        raise SetupConflictError(
            "the Rules Package authority changed since this candidate was shown"
        )
    if problems:
        raise SetupInvalidError("the character is not ready to accept", problems)
    assert setup.selected_package_uuid is not None  # noqa: S101 -- no problems
    options, persistent, heroic, endurance, warrior = preference_offers(
        session, setup.selected_package_uuid, candidate.proposal, now=now
    )
    if refused := strength_refusal(options, primal_strength):
        raise SetupInvalidError(refused)
    if persistent_rage_hidden_initiative is not None and not persistent:
        raise SetupInvalidError(
            "This character has not gained Persistent Rage, so it has no "
            "hidden-Initiative preference to set."
        )
    if heroic_inspiration_hidden_reroll is not None and not heroic:
        raise SetupInvalidError(
            "This character has not gained Resourceful with a Heroic "
            "Inspiration reroll, or Heroic Warrior, so it has no hidden-roll "
            "preference to set."
        )
    if relentless_endurance_hidden_drop is not None and not endurance:
        raise SetupInvalidError(
            "This character has no Relentless Endurance, so it has no "
            "preference to set for it."
        )
    if heroic_warrior_hidden_turn is not None and not warrior:
        raise SetupInvalidError(
            "This character has not gained Heroic Warrior, so it has no "
            "preference to set for it."
        )
    if sneak_attack_hidden_hit is not None and not sneak_attack_offered(
        session, setup.selected_package_uuid, candidate.proposal, now=now
    ):
        raise SetupInvalidError(
            "This character has not gained Sneak Attack, so it has no "
            "preference to set for it."
        )
    if uncanny_metabolism_hidden_initiative is not None and not metabolism_offered(
        session, setup.selected_package_uuid, candidate.proposal, now=now
    ):
        raise SetupInvalidError(
            "This character has not gained Uncanny Metabolism, so it has no "
            "hidden-Initiative preference to set."
        )
    if tactical_mind_hidden_fail is not None and not tactical_offered(
        session, setup.selected_package_uuid, candidate.proposal, now=now
    ):
        raise SetupInvalidError(
            "This character has not gained Tactical Mind, so it has no hidden "
            "failed-check preference to set."
        )
    if alert_hidden_initiative is not None and not alert_offered(
        session, setup.selected_package_uuid, candidate.proposal, now=now
    ):
        raise SetupInvalidError(
            "This character does not hold Alert, so it has no hidden-Initiative "
            "swap preference to set."
        )
    if savage_attacker_hidden_hit is not None and not savage_offered(
        session, setup.selected_package_uuid, candidate.proposal, now=now
    ):
        raise SetupInvalidError(
            "This character does not hold Savage Attacker, so it has no "
            "hidden-hit preference to set."
        )
    bases = base_armor_class_offers(
        session, setup.selected_package_uuid, candidate.proposal, now=now
    )
    if bases and base_armor_class is None:
        raise SetupInvalidError(
            "Choose this character's base Armor Class: its calculations give "
            "different results, and the choice is yours."
        )
    if base_armor_class is not None and base_armor_class not in bases:
        raise SetupInvalidError(
            f"{base_armor_class!r} is not a base Armor Class choice offered for "
            "this character."
        )
    accepted = Dnd5eCharacterState.model_validate(candidate.proposal).model_copy(
        update={
            "primal_strength_skills": (
                tuple(s for s in options if s.value in primal_strength) or None
            ),
            "persistent_rage_hidden_initiative": persistent_rage_hidden_initiative,
            "heroic_inspiration_hidden_reroll": heroic_inspiration_hidden_reroll,
            "relentless_endurance_hidden_drop": relentless_endurance_hidden_drop,
            "heroic_warrior_hidden_turn": heroic_warrior_hidden_turn,
            "sneak_attack_hidden_hit": sneak_attack_hidden_hit,
            "uncanny_metabolism_hidden_initiative": (
                uncanny_metabolism_hidden_initiative
            ),
            "alert_hidden_initiative": alert_hidden_initiative,
            "savage_attacker_hidden_hit": savage_attacker_hidden_hit,
            "tactical_mind_hidden_fail": tactical_mind_hidden_fail,
            **(
                {"base_armor_class": base_armor_class_of(base_armor_class)}
                if base_armor_class is not None
                else {}
            ),
        }
    )
    try:
        # #231 M2 D4: a new character has drawn on no Lay on Hands pool;
        # where its rules are typed it is recorded full, never assumed later.
        package = current_binding(session, setup.selected_package_uuid, now=now)
        accepted = recovery.created_pool(
            authority_index(session, package, now=now), accepted
        )
        stored = character_service.create_character(
            session,
            state.character_sheet_id,
            setup.selected_package_uuid,
            accepted,
            now=now,
        )
        failures = character_service.readiness(session, stored, now=now)
        if failures:
            raise SetupInvalidError(
                "the accepted character is not ready", [str(f) for f in failures]
            )
        # #231 M2: the starting equipment judged above, as holdings, in the
        # same transaction (a repeat Accept returned before reaching here).
        create_starting_holdings(
            session,
            authority_index(session, stored.binding, now=now),
            state.character_sheet_id,
            accepted,
            candidate.starting_equipment,
            now=now,
            grants=candidate.gamemaster_grants,
            recipient=hero(state),
        )
        character = load_turn_character(session, state.character_sheet_id, now=now)
    except StateServiceError as exc:
        raise SetupInvalidError(f"the character could not be recorded: {exc}") from exc
    if not D20RulesSystemAdapter().is_adjudicable(character):
        raise SetupInvalidError("the character is not adjudicable for its binding")
    update_rpg_session_state(
        session,
        state.model_copy(update={"setup_phase": RpgSetupPhase.PLAY_CONFIGURATION}),
    )


def create_starting_holdings(
    session: Session,
    index: AuthorityIndex,
    sheet_id: UUID,
    state: Dnd5eCharacterState,
    recorded: dict[str, Any] | None,
    *,
    now: str,
    grants: list[dict[str, Any]] | None = None,
    recipient: str = "",
) -> None:
    """Create the holdings *recorded* starting equipment and the GameMaster's
    *grants* to *recipient* give *sheet_id* (none when nothing is recorded).
    Judged again first: a problem raises before any item is written. Called
    only at a new character's Accept: a stored sheet never gains these."""
    from afterworlds.services.dnd5e_state.holdings import (
        Holder,
        HolderKind,
        create_item,
    )

    extra, _ = starting_equipment.grants(index, grants, recipient)
    judged = starting_equipment.judge(
        index, state, recorded, ask=False, extra_gp=int(extra.funds_gp or 0)
    )
    problems = [
        *judged.problems,
        *extra.problems,
        *starting_equipment.worn_together(judged, extra),
    ]
    if problems:
        raise SetupInvalidError("the starting equipment is not legal", problems)
    for grant in (*judged.grants, *extra.grants):
        create_item(
            session,
            index,
            Holder(HolderKind.CHARACTER, sheet_id),
            grant.record_key,
            component_key=grant.component_key,
            quantity=grant.quantity,
            equipped=grant.equipped,
            tool_variant=grant.tool_variant,
            now=now,
        )


def complete_setup(
    session: Session,
    story_id: UUID,
    expected_configuration_revision: int,
    *,
    now: str,
) -> None:
    """Confirm the configuration the GM's delivered summary presented and
    enter play. An edit since that summary (a newer revision, or a snapshot
    that no longer matches) is refused; nothing changes."""
    from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
    from afterworlds.services.dnd5e_state.turn import load_turn_character

    state = _state(session, story_id)
    if (
        state.setup_phase is RpgSetupPhase.COMPLETE
        and state.play_status is RpgPlayStatus.IN_PLAY
    ):
        return  # already complete: a repeat returns the current state
    if state.setup_phase is not RpgSetupPhase.PLAY_CONFIGURATION:
        raise SetupConflictError(
            f"setup completes after play configuration, not {state.setup_phase.value}"
        )
    try:
        character = load_turn_character(session, state.character_sheet_id, now=now)
    except (StateServiceError, BindingRefusedError) as exc:
        raise SetupConflictError(
            f"the accepted character is no longer current: {exc}"
        ) from exc
    setup = load_setup(session, _require_node(session, story_id))
    target = setup.configuration_target
    if target is None:
        raise SetupConflictError(
            "ask the GM to summarize the configuration before completing setup"
        )
    if (
        target.configuration_revision != expected_configuration_revision
        or setup.configuration_revision != expected_configuration_revision
        or target.configuration != configuration_snapshot(state)
    ):
        raise SetupConflictError(
            "the configuration changed since the GM summarized it; review the"
            " latest summary before completing setup"
        )
    if character.readiness or not D20RulesSystemAdapter().is_adjudicable(character):
        raise SetupInvalidError(
            "the accepted character is not ready",
            [str(f) for f in character.readiness],
        )
    update_rpg_session_state(
        session,
        state.model_copy(
            update={
                "setup_phase": RpgSetupPhase.COMPLETE,
                "play_status": RpgPlayStatus.IN_PLAY,
            }
        ),
    )


__all__ = [
    "PackageOption",
    "SUPPORTED_SYSTEMS",
    "SetupConflictError",
    "SetupInvalidError",
    "accept_character",
    "anchor_node_id",
    "apply_envelope",
    "available_packages",
    "base_armor_class_offers",
    "choose_origin",
    "complete_setup",
    "configuration_changed",
    "configuration_snapshot",
    "confirm_world",
    "feat_increase_offers",
    "load_setup",
    "order_role_failures",
    "origin_choice_offers",
    "render_setup_block",
    "select_package",
    "validate_candidate",
]
