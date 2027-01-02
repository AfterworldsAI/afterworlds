"""Classed companions: registration, bind and release (CRD Issue 15d, #231
M2, OD-M2-1; party contract K-01, F-01 to F-03, F-11).

Owner ruling OD-M2-1 (27 December 2026): "One Sojourner directs one hero.
The GM runs classed companions with their own persistent sheets, XP and
advancement." A classed companion is a character with its own CRD Issue 2b
sheet that the GameMaster runs; under the SRD it is an NPC, never a player
character (``rules-glossary.md``:1105, :1109, :1167).

Registration is product state beside the 2b document (proposed 2b amendment
M-3): append-only ``rpg_companion_events``, ``bound`` and ``released``, each
written by the delivered Turn that made it (CLAUDE.md invariant 11). The
open set is the sheets whose latest event is ``bound``. A GameMaster's
completion of a bound sheet is its own append-only evidence,
``rpg_companion_completions`` (migration 0065), never a registration.

A bind always creates a **new** sheet and identity; nothing is ever matched
by name. Ordinary names repeat among distinct characters, so only the party
is compared: the hero's own name (impersonation) and an open companion's
label (the GameMaster could not tell them apart) are refused; no other
character's or creature's name is read, so a refusal reveals nothing. A
released companion returns only by **resume**, naming its exact sheet id in
this story: the same sheet, XP, holdings, treatment and history, with no
creation and no new grant. The sheet is validated exactly as setup
validates the hero's (``rpg_setup._judge``: the 2b validator, readiness and
the AC2 legality checks), and every choice its sources leave open must be
made in the proposal: there is no player repair route for a companion, so a
choice setup would leave "for the Sojourner on the sheet" refuses the bind.
A Paladin's or Ranger's recorded spell entitlements are not choices left
open; casting them is M3 and refuses by name where it is attempted.

Release keeps the sheet and its history and is refused while the companion
is in the story's tracked encounter, so no encounter is left with a
combatant nobody runs.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID, uuid4

import sqlalchemy as sa
from sqlalchemy.orm import Session

from afterworlds.models.dnd5e_state import ZeroHitPointTreatment
from afterworlds.models.rpg import (
    CompanionAdvanceProposal,
    CompanionBindProposal,
    CompanionReleaseProposal,
    CompanionResumeProposal,
)
from afterworlds.persistence.orm.character_sheet import RpgCharacterSheetBaseORM
from afterworlds.persistence.orm.dnd5e_state import RpgCompanionEventORM
from afterworlds.persistence.orm.session_state import RpgSessionStateORM

#: One text for an id that is not an open companion of the story, whatever
#: the reason (unknown, another story's, not bound), so nothing about another
#: story is revealed (ADR-021 D8).
NOT_A_COMPANION = "that character is not a classed companion of this story"
#: A ``picks`` key choosing the companion's base Armor Class (Only One Base
#: AC), followed by a :data:`validation.BASE_ARMOR_CLASS_CHOICES` value.
BASE_AC_PREFIX = "base_armor_class:"


@dataclass(frozen=True)
class Companion:
    """An open classed companion: its sheet, party label and the zero-HP
    treatment the GameMaster recorded for it at bind."""

    sheet_id: UUID
    label: str
    treatment: ZeroHitPointTreatment


class CompanionRefused(Exception):  # noqa: N818 - a typed refusal
    """A bind or release the engine refuses; nothing was written."""

    def __init__(self, problems: list[str]) -> None:
        self.problems = problems
        super().__init__("; ".join(problems))


def treatment_of(recorded: str) -> ZeroHitPointTreatment:
    """The recorded choice as the SRD reads it: a companion is a monster
    (an NPC) unless the GameMaster treats that individual like a character
    (``playing-the-game.md``:1215)."""
    if recorded == "character":
        return ZeroHitPointTreatment(
            subject="monster", gamemaster_exception="treat_as_character"
        )
    if recorded == "monster":
        return ZeroHitPointTreatment(subject="monster")
    raise ValueError(f"unknown zero-HP treatment {recorded!r}")


def _latest(session: Session, story_id: UUID) -> dict[str, RpgCompanionEventORM]:
    rows = session.scalars(
        sa.select(RpgCompanionEventORM)
        .where(RpgCompanionEventORM.story_id == str(story_id))
        .order_by(RpgCompanionEventORM.sequence)
    ).all()
    return {row.sheet_id: row for row in rows}


def _companion(row: RpgCompanionEventORM) -> Companion:
    return Companion(
        sheet_id=UUID(row.sheet_id),
        label=row.payload["label"],
        treatment=treatment_of(row.payload["zero_hit_point_treatment"]),
    )


def open_companions(session: Session, story_id: UUID) -> dict[UUID, Companion]:
    """The story's open classed companions, by sheet id."""
    return {
        UUID(sheet): _companion(row)
        for sheet, row in _latest(session, story_id).items()
        if row.kind == "bound"
    }


def companion_of(session: Session, sheet_id: UUID) -> Companion | None:
    """The open companion registration of *sheet_id*, or ``None`` (the hero,
    an unregistered sheet or a released companion)."""
    row = session.scalars(
        sa.select(RpgCompanionEventORM)
        .where(RpgCompanionEventORM.sheet_id == str(sheet_id))
        .order_by(RpgCompanionEventORM.sequence.desc())
        .limit(1)
    ).first()
    return None if row is None or row.kind != "bound" else _companion(row)


def require_companion(session: Session, story_id: UUID, sheet_id: UUID) -> Companion:
    """The open companion *sheet_id* of *story_id*, or :data:`NOT_A_COMPANION`."""
    found = open_companions(session, story_id).get(sheet_id)
    if found is None:
        raise CompanionRefused([NOT_A_COMPANION])
    return found


def _label_problems(
    session: Session, story_id: UUID, name: str, *, joining: UUID | None = None
) -> list[str]:
    """Why *name* cannot label a joining party member: it is the hero's own
    (impersonation) or an open companion's (the GameMaster could not tell
    them apart). Only the party is compared: ordinary names repeat among
    distinct characters, and nothing else's name (a creature's, hidden or
    not) is read, so a refusal reveals nothing outside the party."""
    wanted = name.strip().casefold()
    hero = session.scalars(
        sa.select(RpgCharacterSheetBaseORM.character_name)
        .join(
            RpgSessionStateORM,
            RpgSessionStateORM.character_sheet_id == RpgCharacterSheetBaseORM.sheet_id,
        )
        .where(RpgSessionStateORM.story_id == str(story_id))
    ).first()
    if hero is not None and hero.strip().casefold() == wanted:
        return [f"{name.strip()} is the hero's name; a companion cannot bear it"]
    if any(
        c.label.casefold() == wanted and c.sheet_id != joining
        for c in open_companions(session, story_id).values()
    ):
        return [
            f"{name.strip()} already labels a companion in the party; party "
            "labels must tell companions apart"
        ]
    return []


def _open_choices(index: Any, state: Any) -> list[str]:
    """Each choice the sheet's sources still leave open, with the option
    keys the GameMaster can pick (``picks``)."""
    from afterworlds.pipeline.rpg import (
        feat_legality,
        feature_options,
        fighting_style,
        mastery_legality,
    )

    found: tuple[mastery_legality.Choice | fighting_style.Choice, ...] = (
        *mastery_legality.choices(index, state),
        *fighting_style.choices(index, state),
        *feat_legality.choices(index, state),
        *feature_options.choices(index, state),
    )
    return [
        f"open choice at {c.source}: the GameMaster picks the {c.kind} in "
        "`picks` from: " + "; ".join(f"{o.key} ({o.label})" for o in c.options)
        for c in found
    ]


def _base_ac_listed(offered: tuple[str, ...]) -> str:
    return (
        "open choice at Only One Base AC: the GameMaster picks the base Armor "
        "Class in `picks` from: " + "; ".join(f"{BASE_AC_PREFIX}{o}" for o in offered)
    )


def _base_ac_picked(
    state: Any, picks: tuple[str, ...], offered: tuple[str, ...]
) -> tuple[Any, list[str]]:
    """*state* with the GameMaster's base AC pick among *offered* recorded,
    and why it cannot be (a second pick, or one not offered)."""
    from afterworlds.services.dnd5e_state import validation

    named = [
        k.removeprefix(BASE_AC_PREFIX) for k in picks if k.startswith(BASE_AC_PREFIX)
    ]
    if len(named) > 1:
        return state, ["pick one base Armor Class, not several"]
    if named and named[0] not in offered:
        return state, [
            f"{BASE_AC_PREFIX}{named[0]} is not a base Armor Class choice offered "
            "for this companion"
        ]
    if named:
        chosen = validation.base_armor_class_of(named[0])
        return state.model_copy(update={"base_armor_class": chosen}), []
    return state, []


def judge(
    session: Session,
    story_id: UUID,
    package_uuid: UUID,
    proposal: CompanionBindProposal,
    *,
    now: str,
) -> tuple[Any, list[str]]:
    """``(state, problems)`` for a bind: the sheet with the GameMaster's
    picks made, and why it cannot be bound (empty: it can). Writes nothing.

    As hero Accept does (``rpg_setup.accept``): where the companion's base AC
    calculations differ (:func:`armor_class_legality.setup_choices`), the
    GameMaster picks one (``base_armor_class:`` keys, the ordinary base
    among them) whatever the sheet records, so none is ever assumed; and a
    Lay on Hands pool its typed rule gives is recorded full, since a new
    companion has drawn on nothing (``recovery.created_pool``)."""
    from pydantic import ValidationError

    from afterworlds.models.dnd5e_state import Dnd5eCharacterState
    from afterworlds.pipeline.rpg import (
        armor_class_legality,
        feat_legality,
        feature_options,
        fighting_style,
        mastery_legality,
        recovery,
    )
    from afterworlds.services import rpg_setup
    from afterworlds.services.dnd5e_state.authority import (
        authority_index,
        current_binding,
    )
    from afterworlds.services.dnd5e_state.errors import (
        BindingRefusedError,
        InvalidStateError,
    )

    problems = _label_problems(session, story_id, proposal.name)
    try:
        state = Dnd5eCharacterState.model_validate(proposal.sheet)
    except ValidationError as exc:
        for error in exc.errors()[:10]:
            where = ".".join(str(p) for p in error["loc"]) or "sheet"
            problems.append(f"invalid at {where}: {error['msg']}")
        return None, problems
    try:
        index = authority_index(
            session, current_binding(session, package_uuid, now=now), now=now
        )
    except BindingRefusedError as exc:
        return None, [*problems, f"rules authority unavailable: {exc}"]
    picks = proposal.picks
    known = (
        feat_legality.PREFIX,
        mastery_legality.PREFIX,
        fighting_style.PREFIX,
        feature_options.PREFIX,
        BASE_AC_PREFIX,
    )
    problems += [
        f"pick {k!r} is not an option key a choice offers"
        for k in picks
        if not k.startswith(known)
    ]
    try:
        for module in (feat_legality, mastery_legality, fighting_style):
            mine = tuple(k for k in picks if k.startswith(module.PREFIX))
            state, _ = module.edited(index, state, mine, ())
        options = tuple(k for k in picks if k.startswith(feature_options.PREFIX))
        state, _ = feature_options.chosen(index, state, options)
    except InvalidStateError as exc:
        problems += [str(f) for f in exc.failures]
    offered = armor_class_legality.setup_choices(index, state)
    state, refused = _base_ac_picked(state, picks, offered)
    problems += refused
    if offered and not refused and not any(k.startswith(BASE_AC_PREFIX) for k in picks):
        problems.append(_base_ac_listed(offered))
    state = recovery.created_pool(index, state)
    _, found, _ = rpg_setup._judge(
        session, package_uuid, state.model_dump(mode="json"), [], now=now
    )
    # The hero's open picks go to the Sojourner's setup screen or sheet; a
    # companion has neither, so every open choice is listed for the GM.
    keyed = _open_choices(index, state)
    # Every such problem is a feat_legality choice, which ``keyed`` lists
    # with its keys; with none listed it is kept, never silently dropped.
    problems += [
        p for p in found if not (keyed and "leaves the Sojourner to choose" in p)
    ]
    problems += keyed
    problems += preference_problems(state)
    problems += starting_problems(index, state, proposal)
    return state, problems


def starting_problems(
    index: Any, state: Any, proposal: CompanionBindProposal
) -> list[str]:
    """Why the companion's starting equipment or holdings are not legal
    (#231 M2): where its binding types them, the GameMaster states its
    options, and its holdings are exactly what they and the GameMaster's
    stated grants give. Under a binding that types none (C27), holdings are
    not judged as starting equipment: they are the GameMaster's own
    statement already, so a separate grant is refused rather than doubled."""
    from afterworlds.pipeline.rpg import starting_equipment

    extra, _ = starting_equipment.grants(
        index, proposal.gamemaster_grants, companion(proposal)
    )
    judged = starting_equipment.judge(
        index,
        state,
        proposal.starting_equipment,
        ask=True,
        gamemaster=True,
        extra_gp=int(extra.funds_gp or 0),
    )
    problems = [
        *judged.problems,
        *extra.problems,
        *starting_equipment.worn_together(judged, extra),
    ]
    if not starting_equipment.typed(index, state):
        if proposal.gamemaster_grants:
            problems.append(
                "gamemaster_grants: this binding types no starting equipment, so "
                "the companion's holdings are already your statement; state them "
                "there"
            )
        return problems
    if problems:
        return problems
    return starting_equipment.holdings_problems(
        (*judged.grants, *extra.grants), proposal.holdings
    )


def companion(proposal: CompanionBindProposal) -> str:
    """The recipient code stamps on a GameMaster's grant to a companion."""
    return f"companion:{proposal.name.strip()}"


def preference_problems(state: Any) -> list[str]:
    """Why *state* cannot be a companion's: it sets one of the Sojourner's
    standing preferences (``rpg_setup.PLAYER_PREFERENCES``, the one shared
    list). A companion's choices are the GameMaster's, asked each time, so
    none is ever stored on its sheet (#231 M2, A-41)."""
    from afterworlds.services.rpg_setup import PLAYER_PREFERENCES

    return [
        f"{p} is a standing preference of the Sojourner's and is never set on "
        "a companion's sheet"
        for p in PLAYER_PREFERENCES
        if getattr(state, p, None)
    ]


def bind(
    session: Session,
    story_id: UUID,
    package_uuid: UUID,
    proposal: CompanionBindProposal,
    *,
    turn_id: UUID,
    now: str,
) -> UUID:
    """Create and register the companion in the delivered Turn's
    transaction; its sheet id. Judged again here, against the store the
    Turn commits to; any refusal raises before the caller commits."""
    from datetime import datetime

    from afterworlds.models.character_sheet import RpgCharacterSheetBase
    from afterworlds.persistence.crud.character_sheet import create_rpg_base_sheet
    from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
    from afterworlds.services.dnd5e_state import service as character_service
    from afterworlds.services.dnd5e_state.authority import authority_index
    from afterworlds.services.dnd5e_state.holdings import (
        Holder,
        HolderKind,
        create_item,
    )
    from afterworlds.services.dnd5e_state.turn import load_turn_character

    state, problems = judge(session, story_id, package_uuid, proposal, now=now)
    if problems:
        raise CompanionRefused(problems)
    moment = datetime.fromisoformat(now)
    base = create_rpg_base_sheet(
        session,
        RpgCharacterSheetBase(
            story_id=story_id,
            character_name=proposal.name.strip(),
            created_at=moment,
            updated_at=moment,
        ),
    )
    stored = character_service.create_character(
        session, base.sheet_id, package_uuid, state, now=now
    )
    if failures := character_service.readiness(session, stored, now=now):
        raise CompanionRefused([str(f) for f in failures])
    index = authority_index(session, stored.binding, now=now)
    holder = Holder(HolderKind.CHARACTER, base.sheet_id)
    # Judged equal to the stated holdings; the grants also carry a chosen
    # tool's kind, which a stated holding cannot (#231 M2).
    from afterworlds.pipeline.rpg import starting_equipment

    extra, evidence = starting_equipment.grants(
        index, proposal.gamemaster_grants, companion(proposal)
    )
    grants = starting_equipment.judge(
        index,
        state,
        proposal.starting_equipment,
        ask=False,
        extra_gp=int(extra.funds_gp or 0),
    ).grants
    typed = bool(starting_equipment.typed(index, state))
    for item in (*grants, *extra.grants) if typed else proposal.holdings:
        create_item(
            session,
            index,
            holder,
            item.record_key,
            component_key=item.component_key,
            quantity=item.quantity,
            equipped=item.equipped,
            tool_variant=getattr(item, "tool_variant", None),
            now=now,
        )
    character = load_turn_character(session, base.sheet_id, now=now)
    if not D20RulesSystemAdapter().is_adjudicable(character):
        raise CompanionRefused(["the companion is not adjudicable for its binding"])
    _append(
        session,
        story_id,
        base.sheet_id,
        "bound",
        {
            "label": proposal.name.strip(),
            "zero_hit_point_treatment": proposal.zero_hit_point_treatment,
            "holdings": [i.model_dump(mode="json") for i in proposal.holdings],
            "starting_equipment": proposal.starting_equipment,
            "gamemaster_grants": evidence,
            "reason": proposal.reason,
        },
        turn_id=turn_id,
        now=now,
    )
    return base.sheet_id


def release_problems(
    session: Session, story_id: UUID, proposal: CompanionReleaseProposal
) -> list[str]:
    """Why the release is refused (empty: it is not). Writes nothing."""
    from afterworlds.services.dnd5e_state.coordination import read

    if proposal.subject.kind != "character":
        return [NOT_A_COMPANION]
    try:
        found = require_companion(session, story_id, proposal.subject.subject_id)
    except CompanionRefused as exc:
        return exc.problems
    encounter = read(session, story_id).document.encounter
    if encounter is not None and any(
        e.subject.kind == "character" and e.subject.subject_id == found.sheet_id
        for e in encounter.order
    ):
        return [
            f"{found.label} is in the tracked encounter; end the encounter "
            "before the companion leaves the party"
        ]
    return []


def release(
    session: Session,
    story_id: UUID,
    proposal: CompanionReleaseProposal,
    *,
    turn_id: UUID,
    now: str,
) -> None:
    """End the registration in the delivered Turn's transaction; the sheet
    and its history stay."""
    if problems := release_problems(session, story_id, proposal):
        raise CompanionRefused(problems)
    _append(
        session,
        story_id,
        proposal.subject.subject_id,
        "released",
        {"reason": proposal.reason},
        turn_id=turn_id,
        now=now,
    )


def _last_bound(
    session: Session, story_id: UUID, sheet_id: UUID
) -> RpgCompanionEventORM | None:
    return session.scalars(
        sa.select(RpgCompanionEventORM)
        .where(
            RpgCompanionEventORM.story_id == str(story_id),
            RpgCompanionEventORM.sheet_id == str(sheet_id),
            RpgCompanionEventORM.kind == "bound",
        )
        .order_by(RpgCompanionEventORM.sequence.desc())
        .limit(1)
    ).first()


def resume_problems(
    session: Session, story_id: UUID, proposal: CompanionResumeProposal, *, now: str
) -> list[str]:
    """Why a released companion cannot rejoin by its exact sheet id (empty:
    it can). Writes nothing. The hero, an unregistered sheet, a creature,
    another story's or an unknown id share :data:`NOT_A_COMPANION`."""
    from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
    from afterworlds.services.dnd5e_state.turn import load_turn_character

    if proposal.subject.kind != "character":
        return [NOT_A_COMPANION]
    sheet_id = proposal.subject.subject_id
    last = _latest(session, story_id).get(str(sheet_id))
    if last is None:
        return [NOT_A_COMPANION]
    if last.kind == "bound":
        return [f"{last.payload['label']} is already in the party"]
    bound = _last_bound(session, story_id, sheet_id)
    assert bound is not None  # a release follows a bind
    label = bound.payload["label"]
    if problems := _label_problems(session, story_id, label, joining=sheet_id):
        return problems
    try:
        character = load_turn_character(session, sheet_id, now=now)
    except Exception:  # noqa: BLE001 - any unreadable sheet refuses alike
        character = None
    if character is None or not D20RulesSystemAdapter().is_adjudicable(character):
        return [
            f"{label}'s sheet is not adjudicable under its binding, so it cannot "
            "rejoin; nothing was changed"
        ]
    return []


def resume(
    session: Session,
    story_id: UUID,
    proposal: CompanionResumeProposal,
    *,
    turn_id: UUID,
    now: str,
) -> None:
    """Reopen a released companion's registration on its own sheet in the
    delivered Turn's transaction. Nothing is created or granted: its XP,
    holdings, state and history are the sheet's as released; its label and
    zero-HP treatment are those it was bound with."""
    if problems := resume_problems(session, story_id, proposal, now=now):
        raise CompanionRefused(problems)
    bound = _last_bound(session, story_id, proposal.subject.subject_id)
    assert bound is not None
    _append(
        session,
        story_id,
        proposal.subject.subject_id,
        "bound",
        {
            "label": bound.payload["label"],
            "zero_hit_point_treatment": bound.payload["zero_hit_point_treatment"],
            "resumed_from": bound.event_id,
            "reason": proposal.reason,
        },
        turn_id=turn_id,
        now=now,
    )


def _level(
    session: Session,
    story_id: UUID,
    proposal: CompanionAdvanceProposal,
    *,
    expected_revision: int | None,
    confirm: bool,
    dice: Any,
    turn_id: UUID | None,
    now: str,
) -> Any:
    from afterworlds.pipeline.rpg.advancement import LevelPicks
    from afterworlds.services import rpg_sheet
    from afterworlds.services.dnd5e_state import service as character_service

    sheet = proposal.subject.subject_id
    if proposal.subject.kind != "character":
        raise CompanionRefused([NOT_A_COMPANION])
    require_companion(session, story_id, sheet)
    revision = (
        character_service.read_character(session, sheet).revision
        if expected_revision is None
        else expected_revision
    )
    if proposal.completion:
        return _complete(
            session,
            story_id,
            proposal,
            revision=revision,
            confirm=confirm,
            turn_id=turn_id,
            now=now,
        )
    assert proposal.class_record_key is not None and proposal.hit_points is not None
    return rpg_sheet.advance(
        session,
        story_id,
        proposal.class_record_key,
        proposal.hit_points,
        expected_revision=revision,
        confirm=confirm,
        dice=dice,
        now=now,
        weapon_mastery=proposal.weapon_mastery,
        picks=LevelPicks(
            subclass=proposal.subclass,
            primal_knowledge=proposal.primal_knowledge,
            relinquish=proposal.relinquish,
            replacement=proposal.replacement,
            chain=proposal.chain,
            specialize=proposal.specialize,
            domain=proposal.domain,
            forgo=proposal.forgo,
            fighting_style=proposal.fighting_style,
        ),
        companion=sheet,
        choose=proposal.picks,
        turn_id=turn_id,
    )


def level_picked(
    index: Any, state: Any, picks: tuple[str, ...]
) -> tuple[Any, tuple[str, ...]]:
    """*state*, one level gained, with the GameMaster's *picks* for what the
    level leaves open, and what they record (#231 M2, K-06, K-10). Applied in
    the order the hero's sheet repair applies them (``rpg_sheet._full_repair``):
    feats and increases first, since a Constitution increase changes the
    maximum, then Weapon Mastery kinds, Fighting Style, then proficiency
    grants such as Expertise. Each key must be an option offered on the
    state it is made on, so nothing is granted that no source gives. A
    choice still open refuses, listing its keys, as a bind does: a companion
    has no player sheet route to finish it."""
    from afterworlds.pipeline.rpg import proficiency_legality
    from afterworlds.services.dnd5e_state.errors import (
        FailureCode,
        InvalidStateError,
        StateFailure,
    )

    state, lines = _picked(index, state, picks)
    still = _open_choices(index, state) + [
        f"open choice at {c.source.record_key}: the GameMaster picks the "
        f"{c.kind} in `picks` from: "
        + "; ".join(
            f"{proficiency_legality.grant_key(o.grant)} "
            f"({proficiency_legality.describe(o.grant)})"
            for o in c.options
        )
        for c in proficiency_legality.open_choices(index, state)
    ]
    if still:
        raise InvalidStateError(
            tuple(
                StateFailure(FailureCode.MISSING_STATE, "level_history", p)
                for p in still
            )
        )
    return state, lines


def _picked(
    index: Any, state: Any, picks: tuple[str, ...]
) -> tuple[Any, tuple[str, ...]]:
    """*state* with *picks* made in :func:`level_picked`'s order, and what
    they record; a key no choice of the state it is made on offers refuses."""
    from afterworlds.pipeline.rpg import (
        feat_legality,
        feature_options,
        fighting_style,
        mastery_legality,
        proficiency_legality,
    )

    lines: list[str] = []
    rest = picks
    for module in (feat_legality, mastery_legality, fighting_style):
        mine = tuple(k for k in rest if k.startswith(module.PREFIX))
        rest = tuple(k for k in rest if not k.startswith(module.PREFIX))
        if mine:
            state, done = module.edited(index, state, mine, ())
            lines += done
    # A gained feature's standing option (Hunter's Prey), offered by
    # :func:`_open_choices` and judged as a bind judges it.
    options = tuple(k for k in rest if k.startswith(feature_options.PREFIX))
    rest = tuple(k for k in rest if k not in options)
    state, done = feature_options.chosen(index, state, options)
    lines += done
    if rest:
        state, done, _ = proficiency_legality.edited(index, state, rest, ())
        lines += done
    return state, tuple(lines)


def _missing_grants(index: Any, state: Any) -> dict[str, Any]:
    """The fixed grants *state*'s held sources state and it does not record
    (a legacy sheet's Thieves' Cant), by their ``picks`` keys."""
    from afterworlds.pipeline.rpg import proficiency_legality as pl

    if not pl.stated(index, state):
        return {}
    return {pl.grant_key(g): g for g in pl.report(index, state).missing}


def completion_offers(index: Any, state: Any) -> dict[str, Any]:
    """What an open companion's stored sheet still leaves open, by the keys a
    ``completion`` takes (#231 M2), for the GameMaster's scene; empty when
    nothing is. A base Armor Class is open where none is recorded and the
    calculations differ, or where the recorded one fails; every other open
    choice is :func:`_listed`'s. Reads only; nothing is written."""
    from afterworlds.pipeline.rpg import armor_class_legality

    out: dict[str, Any] = {}
    if (
        state.base_armor_class is None
        and armor_class_legality.setup_choices(index, state)
    ) or armor_class_legality.failures(index, state):
        out["base_armor_class"] = [
            f"{BASE_AC_PREFIX}{c}" for c in armor_class_legality.choices(index, state)
        ]
    if missing := _missing_grants(index, state):
        out["missing_grants"] = list(missing)
    if listed := _listed(index, state):
        out["choices"] = listed
    return out


def recorded_choices(index: Any, state: Any) -> dict[str, Any]:
    """The choices an open companion's stored sheet already records that
    have other legal values, each with its recorded key and every legal key
    (the recorded one among them), for the GameMaster's private scene
    (#231 M2). Nothing here is missing: a recorded choice stands as recorded,
    and a ``completion`` may change it only as the GameMaster decides (as the
    hero's sheet route may). Empty when none. Reads only."""
    from afterworlds.pipeline.rpg import armor_class_legality
    from afterworlds.services.dnd5e_state import validation

    out: dict[str, Any] = {}
    recorded = validation.base_armor_class_choice(state)
    legal = armor_class_legality.choices(index, state)
    if (
        state.base_armor_class is not None
        and recorded in legal
        and len(legal) > 1
        and not armor_class_legality.failures(index, state)
    ):
        out["base_armor_class"] = {
            "recorded": f"{BASE_AC_PREFIX}{recorded}",
            "legal": [f"{BASE_AC_PREFIX}{c}" for c in legal],
        }
    return out


def completed(
    index: Any, state: Any, picks: tuple[str, ...]
) -> tuple[Any, tuple[str, ...]]:
    """*state* as stored with the GameMaster's *picks* completing it, and
    what changed (#231 M2). Each key names a missing fixed grant
    (:func:`_missing_grants`), a base Armor Class among
    :func:`armor_class_legality.choices` (the player's sheet route's; it may
    replace a recorded choice, as the hero's ``set_base_armor_class`` may),
    or an option of a choice the sheet leaves open (:func:`_picked`).
    Nothing else moves: no level, Hit Points, resource, holding or other
    grant, and no Lay on Hands pool (what an unrecorded pool has spent is
    unknown; a Long Rest records it). A key nothing offers, or picks that
    change nothing, refuse."""
    from afterworlds.pipeline.rpg import armor_class_legality
    from afterworlds.pipeline.rpg import proficiency_legality as pl
    from afterworlds.services.dnd5e_state import validation
    from afterworlds.services.dnd5e_state.errors import (
        FailureCode,
        InvalidStateError,
        StateFailure,
    )

    def refuse(detail: str) -> InvalidStateError:
        return InvalidStateError(
            (StateFailure(FailureCode.INCONSISTENT, "completion", detail),)
        )

    if len(set(picks)) != len(picks):
        raise refuse("a key is named twice")
    missing = _missing_grants(index, state)
    fixed = [missing[k] for k in picks if k in missing]
    lines: list[str] = []
    if fixed:
        fields = {
            name: tuple(getattr(state, name) or ()) + gained
            for name, kind in pl.GRANT_FIELDS.items()
            if (gained := tuple(g for g in fixed if isinstance(g, kind)))
        }
        state = state.model_copy(update=fields)
        lines += [f"{pl.describe(g)} from {pl.where(g.source)} added" for g in fixed]
    before = validation.base_armor_class_choice(state)
    bases = tuple(k for k in picks if k.startswith(BASE_AC_PREFIX))
    offered = armor_class_legality.choices(index, state)
    state, refused = _base_ac_picked(state, bases, offered)
    if refused:
        raise refuse(refused[0])
    after = validation.base_armor_class_choice(state)
    if bases and after != before:
        lines.append(f"base Armor Class: {before or 'none'} -> {after}")
    rest = tuple(k for k in picks if k not in missing and k not in bases)
    state, done = _picked(index, state, rest)
    lines += done
    if not lines:
        raise refuse("these picks change nothing the sheet leaves open")
    return state, tuple(lines)


def _complete(
    session: Session,
    story_id: UUID,
    proposal: CompanionAdvanceProposal,
    *,
    revision: int,
    confirm: bool,
    turn_id: UUID | None,
    now: str,
) -> tuple[str, ...]:
    """The GameMaster's completion of an open companion's stored sheet
    (:func:`completed`), written on *revision* in the delivered Turn's
    transaction when *confirm*, with its append-only evidence row
    (``rpg_companion_completions``: the Turn, the picks and each changed
    field before and after); judged alike either way. A second completion of
    the same sheet in one Turn, or on a revision already completed, is stale
    and writes nothing."""
    from afterworlds.persistence.orm.dnd5e_state import RpgCompanionCompletionORM
    from afterworlds.services import rpg_sheet
    from afterworlds.services.dnd5e_state import service as character_service
    from afterworlds.services.dnd5e_state.authority import (
        authority_index,
        require_current,
    )
    from afterworlds.services.dnd5e_state.errors import (
        AffectedEventsPendingError,
        StaleRevisionError,
    )

    sheet = proposal.subject.subject_id
    stored = character_service.read_character(session, sheet)
    if stored.revision != revision:
        raise StaleRevisionError(
            f"the sheet is at revision {stored.revision}, not {revision}"
        )
    require_current(session, stored.binding, now=now)
    if rpg_sheet._unresolved_sequences(session, story_id):  # noqa: SLF001
        raise AffectedEventsPendingError(
            "finish the roll or turn in progress before changing the sheet"
        )
    index = authority_index(session, stored.binding, now=now)
    state, lines = completed(index, stored.state, proposal.picks)
    rpg_sheet._judge_revision(index, stored.state, state)  # noqa: SLF001
    if not confirm:
        return lines
    assert turn_id is not None  # a delivered Turn's completion
    before = stored.state.model_dump(mode="json")
    after = state.model_dump(mode="json")
    changed = sorted(k for k in after if after[k] != before.get(k))
    last = session.execute(
        sa.select(sa.func.max(RpgCompanionCompletionORM.sequence)).where(
            RpgCompanionCompletionORM.story_id == str(story_id)
        )
    ).scalar()
    session.add(
        RpgCompanionCompletionORM(
            event_id=str(uuid4()),
            story_id=str(story_id),
            sheet_id=str(sheet),
            sequence=(last or 0) + 1,
            sheet_revision=revision,
            turn_id=str(turn_id),
            payload={
                "picks": list(proposal.picks),
                "reason": proposal.reason,
                "changes": list(lines),
                "before": {k: before.get(k) for k in changed},
                "after": {k: after[k] for k in changed},
            },
            recorded_at=now,
        )
    )
    try:
        session.flush()
    except sa.exc.IntegrityError as exc:
        raise StaleRevisionError(
            f"story {story_id}'s companion completions changed"
        ) from exc
    rpg_sheet.revise_character(
        session, sheet, state, expected_revision=revision, now=now
    )
    return lines


def _listed(index: Any, state: Any) -> list[dict[str, Any]]:
    """Every choice *state* leaves open, with the keys ``picks`` takes."""
    from afterworlds.pipeline.rpg import (
        feat_legality,
        feature_options,
        fighting_style,
        mastery_legality,
        proficiency_legality,
    )

    found: list[dict[str, Any]] = [
        {
            "choice": str(c.source),
            "kind": c.kind,
            "remaining": c.remaining,
            "options": [o.key for o in c.options],
        }
        for module in (feat_legality, mastery_legality, fighting_style, feature_options)
        for c in module.choices(index, state)
    ]
    found += [
        {
            "choice": c.source.record_key,
            "kind": c.kind,
            "remaining": c.remaining,
            "options": [proficiency_legality.grant_key(o.grant) for o in c.options],
        }
        for c in proficiency_legality.open_choices(index, state)
    ]
    return found


def _with_follow_ups(index: Any, state: Any) -> list[dict[str, Any]]:
    """:func:`_listed`, each feat taken showing under ``then`` the choices it
    opens in turn (an Ability Score Improvement's increase), so the
    GameMaster can name both in one proposal."""
    from afterworlds.pipeline.rpg import feat_legality

    found = _listed(index, state)
    for choice in found:
        then: dict[str, list[dict[str, Any]]] = {}
        for option in choice["options"]:
            if not option.startswith(feat_legality.PREFIX):
                continue
            taken, _ = feat_legality.edited(index, state, (option,), ())
            opened = [c for c in _listed(index, taken) if c not in found]
            if opened:
                then[option] = opened
        if then:
            choice["then"] = then
    return found


def level_offers(index: Any, state: Any) -> list[dict[str, Any]]:
    """What an open companion's next level in each class it holds takes, for
    the GameMaster's mechanical scene (#231 M2, K-10): the named fields'
    options and, by the keys ``picks`` takes, every choice the gained level
    leaves open (per subclass when the level brings one). Empty when the
    companion cannot gain a level now (Experience Points or sheet order:
    ``rpg_sheet.advancement_blockers``). Reads only; nothing is written."""
    from afterworlds.pipeline.rpg import advancement, proficiency_legality
    from afterworlds.services import rpg_sheet

    if rpg_sheet.advancement_blockers(index, state):
        return []
    key_of = proficiency_legality.grant_key
    offers: list[dict[str, Any]] = []
    for held in state.classes or ():
        cls = held.class_record_key
        offer: dict[str, Any] = {
            "class_record_key": cls,
            "class_level": held.level + 1,
        }
        offers.append(offer)
        refusal = advancement.gain_refusal(index, state, cls)
        if refusal is not None:
            offer["refusal"] = refusal
            continue
        found = advancement.level_choices(index, state, cls) or (
            advancement.LevelChoices()
        )
        primal: dict[str, Any] = {}
        if found.primal_knowledge:
            offer["primal_knowledge"] = [key_of(g) for g in found.primal_options]
            if found.exchanges:
                offer["primal_knowledge_exchanges"] = [
                    {
                        "relinquish": key_of(e.grant),
                        "replacements": [key_of(g) for g in e.replacements],
                        "first": e.first,
                        "then": list(e.then),
                    }
                    for e in found.exchanges
                ]
            if found.fallback:
                offer["primal_knowledge_specialize"] = [
                    s.model_dump(mode="json", exclude={"source"})
                    for s in found.specialize
                ]
            # Any answer: what else the level leaves open does not turn on it.
            if found.primal_options:
                primal = {"primal_knowledge": key_of(found.primal_options[0])}
            elif found.exchanges:
                first = next(e for e in found.exchanges if e.first)
                primal = {
                    "relinquish": key_of(first.grant),
                    "replacement": key_of(first.replacements[0]),
                }
            else:
                primal = {"forgo": True}
        if found.fighting_style:
            offer["fighting_style"] = list(found.fighting_style)

        listed = {
            s: _with_follow_ups(
                index,
                advancement.gained_state(
                    index,
                    state,
                    cls,
                    rpg_sheet.FIXED_GAIN,
                    picks=advancement.LevelPicks(subclass=s, **primal),
                ),
            )
            for s in found.subclasses or (None,)
        }
        if found.subclasses:
            offer["subclass"] = {s: {"picks": p} for s, p in listed.items()}
        else:
            offer["picks"] = listed[None]
    return offers


class _NoDice:
    def roll(self, expression: str) -> Any:
        raise AssertionError("a preview rolls no die")


def advance_problems(
    session: Session, story_id: UUID, proposal: CompanionAdvanceProposal, *, now: str
) -> list[str]:
    """Why the GameMaster's level for the companion is refused (empty: it is
    not), by :func:`rpg_sheet.advance`'s own validation. Writes nothing and
    rolls no die (#231 M2, K-10)."""
    from afterworlds.services.dnd5e_state.errors import StateServiceError

    try:
        _level(
            session,
            story_id,
            proposal,
            expected_revision=None,
            confirm=False,
            dice=_NoDice(),
            turn_id=None,
            now=now,
        )
    except CompanionRefused as exc:
        return exc.problems
    except StateServiceError as exc:
        failures = getattr(exc, "failures", None)
        return [f.detail for f in failures] if failures else [str(exc)]
    return []


def advance(
    session: Session,
    story_id: UUID,
    proposal: CompanionAdvanceProposal,
    *,
    expected_revision: int,
    turn_id: UUID,
    dice: Any,
    now: str,
) -> Any:
    """The companion's level, gained in the delivered Turn's transaction on
    the revision the Turn read, its die (if rolled) drawn by the server only
    after validation, with one ``advanced`` event naming the Turn (A-26,
    A-27). A refusal or a stale revision writes nothing."""
    return _level(
        session,
        story_id,
        proposal,
        expected_revision=expected_revision,
        confirm=True,
        dice=dice,
        turn_id=turn_id,
        now=now,
    )


def _append(
    session: Session,
    story_id: UUID,
    sheet_id: UUID,
    kind: str,
    payload: dict[str, Any],
    *,
    turn_id: UUID,
    now: str,
) -> None:
    from afterworlds.services.dnd5e_state.errors import StaleRevisionError

    last = session.execute(
        sa.select(sa.func.max(RpgCompanionEventORM.sequence)).where(
            RpgCompanionEventORM.story_id == str(story_id)
        )
    ).scalar()
    session.add(
        RpgCompanionEventORM(
            event_id=str(uuid4()),
            story_id=str(story_id),
            sheet_id=str(sheet_id),
            sequence=(last or 0) + 1,
            kind=kind,
            turn_id=str(turn_id),
            payload=payload,
            recorded_at=now,
        )
    )
    try:
        session.flush()
    except sa.exc.IntegrityError as exc:
        raise StaleRevisionError(
            f"story {story_id}'s companion registrations changed"
        ) from exc


__all__ = [
    "NOT_A_COMPANION",
    "Companion",
    "CompanionRefused",
    "advance",
    "advance_problems",
    "bind",
    "companion_of",
    "judge",
    "level_offers",
    "level_picked",
    "open_companions",
    "release",
    "release_problems",
    "require_companion",
    "resume",
    "resume_problems",
    "treatment_of",
]
