"""2b state at the turn boundary: the character a turn reads, and the hold.

* :class:`TurnCharacter` is what an adjudicating turn consumes: the stored
  character (state, revision, exact binding) and its readiness under that
  binding. :func:`load_turn_character` refuses a binding that is not current.
* :func:`require_unchanged` is the commit-time recheck: a turn's writes commit
  only if the character's revision and binding are what the turn read.
* :class:`RpgTurnHold` brackets an RPG turn with a durable lease
  (:mod:`.leases`), and after the turn's transaction ends lets held shared
  changes activate and held adoptions proceed (:func:`after_events`).
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from dataclasses import dataclass, replace
from uuid import UUID, uuid4

import sqlalchemy as sa
from sqlalchemy.orm import Session, sessionmaker

from afterworlds.ingestion.mechanical.representation import ConditionKind, ToolVariant
from afterworlds.models.dnd5e_state import ZeroHitPointTreatment
from afterworlds.models.enums import ConditionVisibility
from afterworlds.models.rpg import SheetEffect
from afterworlds.models.rules_package import RulesPackageBinding
from afterworlds.persistence.orm.dnd5e_state import (
    Dnd5eCharacterStateORM,
    Dnd5eCreatureORM,
)
from afterworlds.persistence.orm.rules_authority import SharedRuleChangeORM
from afterworlds.services.companions import companion_of
from afterworlds.services.dnd5e_state import adoption, leases, shared_changes
from afterworlds.services.dnd5e_state.authority import AuthorityIndex, authority_index
from afterworlds.services.dnd5e_state.effects import apply_effects
from afterworlds.services.dnd5e_state.errors import (
    StaleRevisionError,
    StateFailure,
    SubjectNotFoundError,
)
from afterworlds.services.dnd5e_state.holdings import (
    Holder,
    HolderKind,
    ItemInstance,
    items_held_by,
)
from afterworlds.services.dnd5e_state.service import (
    read_character,
    read_creature,
    readiness,
)
from afterworlds.services.dnd5e_state.store import StoredCharacter, StoredCreature

__all__ = [
    "RpgTurnHold",
    "TurnCharacter",
    "TurnCreature",
    "TurnSubject",
    "advanced",
    "after_events",
    "load_turn_character",
    "load_turn_creature",
    "require_holdings_unchanged",
    "require_story_unchanged",
    "story_revisions",
    "require_unchanged",
    "ITEM_QUANTITY",
    "spent_items",
    "with_effects",
    "with_possible",
]

_log = logging.getLogger(__name__)


@dataclass(frozen=True)
class TurnCharacter:
    stored: StoredCharacter
    #: Missing or invalid state under the binding; empty when ready.
    readiness: tuple[StateFailure, ...]
    #: The item instances the character holds.
    items: tuple[ItemInstance, ...] = ()
    #: The exact effective authority the character's binding names (CRD Issue
    #: 15c): the only authority adjudication reads for this character.
    index: AuthorityIndex | None = None
    #: Instance ids of conditions the preflight projected (an earlier
    #: operation might apply them): never established state.
    speculative: frozenset[str] = frozenset()
    #: The aura holders the GameMaster named as covering it in the operation
    #: being checked or resolved (CRD Issue 15d, :func:`.auras.cover`): set
    #: for that operation alone, never read from the store.
    aura_cover: tuple[TurnCharacter, ...] = ()
    #: #231 M2 (A-33): an open classed companion's zero-HP treatment, as the
    #: GameMaster recorded it at bind (``services.companions``), read with
    #: the character. ``None``: the hero or a sheet that is not a companion.
    zero_hit_point_treatment: ZeroHitPointTreatment | None = None

    @property
    def sheet_id(self) -> UUID:
        return self.stored.sheet_id

    @property
    def subject_id(self) -> UUID:
        return self.stored.sheet_id

    @property
    def ready(self) -> bool:
        return not self.readiness


@dataclass(frozen=True)
class TurnCreature:
    """A continuing creature a turn reads as an independent subject (CRD Issue
    15c): its own state, revision and exact binding, held items and authority.
    """

    stored: StoredCreature
    readiness: tuple[StateFailure, ...]
    items: tuple[ItemInstance, ...] = ()
    index: AuthorityIndex | None = None
    speculative: frozenset[str] = frozenset()
    #: The sunlight determination made for it in the operation being checked
    #: or resolved (CRD Issue 15d): set for that operation alone from the
    #: proposal's own call, never read from the store. ``None`` otherwise.
    in_sunlight: bool | None = None
    #: As :attr:`TurnCharacter.aura_cover`.
    aura_cover: tuple[TurnCharacter, ...] = ()

    @property
    def subject_id(self) -> UUID:
        return self.stored.creature_id

    @property
    def ready(self) -> bool:
        return not self.readiness


#: One subject of a turn: the acting character, or another character or
#: creature an operation targets.
TurnSubject = TurnCharacter | TurnCreature


def advanced(
    actor: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
    effects: tuple[SheetEffect, ...],
) -> tuple[TurnCharacter, dict[tuple[str, str], TurnSubject]]:
    """The turn's view of *actor* and *subjects* after *effects*, in memory.

    Each keeps the revision and binding it was read at, so the commit-time
    recheck is unchanged; only later operations of the same turn read the
    advanced state. An effect without a subject is the actor's.
    """
    grouped: dict[tuple[str, str], list[SheetEffect]] = {}
    for effect in effects:
        key = (
            ("character", str(actor.subject_id))
            if effect.subject_id is None
            else (str(effect.subject_kind), str(effect.subject_id))
        )
        grouped.setdefault(key, []).append(effect)
    out = dict(subjects)
    for key, group in grouped.items():
        if key == ("character", str(actor.subject_id)):
            actor = with_effects(actor, group)
        elif key in out:
            out[key] = with_effects(out[key], group)
        else:
            raise ValueError(f"an effect names {key}, which this turn did not read")
    return actor, out


def with_effects[T: TurnSubject](subject: T, effects: list[SheetEffect]) -> T:
    """*subject* after *effects*, in memory; revision and binding as read."""
    stored: StoredCharacter | StoredCreature = subject.stored
    state = apply_effects(
        stored.state, tuple(e for e in effects if e.target != ITEM_QUANTITY)
    )
    stored = replace(stored, state=state)  # type: ignore[arg-type]
    held = [e for e in effects if e.target == ITEM_QUANTITY]
    # #231 M2 gear: an item an ``item_grant`` creates, held from then on.
    made = [e for e in held if "create" in json.loads(e.value_json)]
    items = spent_items(
        (*subject.items, *(_created(subject, e) for e in made)),
        [e for e in held if e not in made],
    )
    return replace(subject, stored=stored, items=items)  # type: ignore[arg-type]


def _created(subject: TurnSubject, effect: SheetEffect) -> ItemInstance:
    """The item a ``create`` effect makes for *subject*, as the commit will
    (:func:`.holdings.create_item` with the same id), revision 1."""
    value = json.loads(effect.value_json)
    made = value["create"]
    kind = (
        HolderKind.CREATURE
        if isinstance(subject, TurnCreature)
        else (HolderKind.CHARACTER)
    )
    return ItemInstance(
        item_id=UUID(value["item_id"]),
        story_id=subject.stored.story_id,
        record_key=made["record_key"],
        component_key=made.get("component_key"),
        quantity=int(made["quantity"]),
        holder=Holder(kind, subject.subject_id),
        equipped=False,
        attuned_subject_id=None,
        charges_remaining=made.get("charges_remaining"),
        applied_poison_record_key=None,
        revision=1,
        tool_variant=(
            ToolVariant(made["tool_variant"]) if made.get("tool_variant") else None
        ),
    )


#: The effect target that expends a held item (ammunition): ``value_json`` is
#: ``{"item_id": ..., "spend": n}``, applied to holdings, never to state.
ITEM_QUANTITY = "item_quantity"


def spent_items(
    items: tuple[ItemInstance, ...], effects: list[SheetEffect]
) -> tuple[ItemInstance, ...]:
    """*items* after the expenditures in *effects*; an item spent to zero is
    gone. Revisions stay as read: the commit applies them by CAS."""
    spend: dict[str, int] = {}
    #: #231 M2 D4: a use of a held item (a Healer's Kit), ``{"item_id": ...,
    #: "charges": n}``: the charges left, absolute.
    charges: dict[str, int] = {}
    #: #231 M2 gear: armor or a Shield donned or doffed, ``{"item_id": ...,
    #: "equipped": bool}`` (:mod:`afterworlds.pipeline.rpg.don_doff`).
    worn: dict[str, bool] = {}
    for effect in effects:
        value = json.loads(effect.value_json)
        if "charges" in value or "equipped" in value:
            if "charges" in value:
                charges[value["item_id"]] = int(value["charges"])
            if "equipped" in value:
                worn[value["item_id"]] = bool(value["equipped"])
            continue
        spend[value["item_id"]] = spend.get(value["item_id"], 0) + int(value["spend"])
    if set(spend) & {*charges, *worn}:
        raise ValueError("an item is both spent and used in one record set")
    out = []
    for item in items:
        left = item.quantity - spend.pop(str(item.item_id), 0)
        if left < 0:
            raise ValueError(f"item {item.item_id} is spent below zero")
        if str(item.item_id) in charges:
            item = replace(item, charges_remaining=charges.pop(str(item.item_id)))
        if str(item.item_id) in worn:
            item = replace(item, equipped=worn.pop(str(item.item_id)))
        if left:
            out.append(replace(item, quantity=left))
    if spend or charges or worn:
        raise ValueError(f"items not held: {sorted({*spend, *charges, *worn})}")
    return tuple(out)


def with_possible(
    actor: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
    possible: dict[tuple[str, str], set[ConditionKind]],
) -> tuple[TurnCharacter, dict[tuple[str, str], TurnSubject]]:
    """*actor* and *subjects* with every condition in *possible* present, for
    the preflight: a condition the subject already has is not added twice."""
    present = {key: _conditions_of(actor, subjects, key) for key in possible}
    # Fresh ids, recorded on each subject as speculative: provenance is
    # carried, never read from an id's text (a stored id may be anything).
    ids = {
        (key, kind): f"possible:{uuid4()}"
        for key, kinds in possible.items()
        for kind in kinds
    }
    effects = tuple(
        SheetEffect(
            target=kind.value,
            operation="apply_condition",
            value_json=json.dumps(
                {
                    "instance_id": ids[(key, kind)],
                    "condition": kind.value,
                    "visibility": ConditionVisibility.VISIBLE.value,
                    **({"level": 1} if kind is ConditionKind.EXHAUSTION else {}),
                }
            ),
            subject_kind=key[0],  # type: ignore[arg-type]
            subject_id=key[1],  # type: ignore[arg-type]
        )
        for key, kinds in possible.items()
        for kind in sorted(kinds)
        if (have := present[key]) is not None and kind not in have
    )
    actor, out = advanced(actor, subjects, effects)
    added: dict[tuple[str, str], set[str]] = {}
    for effect in effects:
        key = (str(effect.subject_kind), str(effect.subject_id))
        added.setdefault(key, set()).add(json.loads(effect.value_json)["instance_id"])
    actor_key = ("character", str(actor.subject_id))
    if actor_key in added:
        actor = replace(actor, speculative=actor.speculative | added.pop(actor_key))
    for key, new in added.items():
        if key in out:
            out[key] = replace(out[key], speculative=out[key].speculative | new)
    return actor, out


def _conditions_of(
    actor: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
    key: tuple[str, str],
) -> set[ConditionKind] | None:
    """The subject's recorded conditions, or ``None`` when it records none
    (its operations refuse that as missing state)."""
    subject = actor if key == ("character", str(actor.subject_id)) else subjects[key]
    conditions = subject.stored.state.conditions
    return None if conditions is None else {c.condition for c in conditions}


def load_turn_creature(
    session: Session, story_id: UUID, creature_id: UUID, *, now: str
) -> TurnCreature:
    """A creature of *story_id*, read with its exact binding; refuses a
    creature of another story or a non-current binding (typed)."""
    stored = read_creature(session, creature_id)
    if stored.story_id != story_id:
        raise SubjectNotFoundError(f"creature {creature_id} is not in story {story_id}")
    items = items_held_by(session, Holder(HolderKind.CREATURE, stored.creature_id))
    ready = readiness(session, stored, now=now)
    index = authority_index(session, stored.binding, now=now)
    return TurnCreature(stored, ready, items, index)


def load_turn_character(session: Session, sheet_id: UUID, *, now: str) -> TurnCharacter:
    """The character a turn reads; refuses a non-current binding (typed)."""
    stored = read_character(session, sheet_id)
    items = items_held_by(session, Holder(HolderKind.CHARACTER, stored.sheet_id))
    ready = readiness(session, stored, now=now)
    index = authority_index(session, stored.binding, now=now)
    companion = companion_of(session, stored.sheet_id)
    return TurnCharacter(
        stored,
        ready,
        items,
        index,
        zero_hit_point_treatment=None if companion is None else companion.treatment,
    )


def require_unchanged(
    session: Session,
    sheet_id: UUID,
    revision: int,
    binding: RulesPackageBinding,
    *,
    kind: str = "character",
) -> None:
    """Refuse a commit computed against a superseded revision or binding, for
    a character (by sheet id) or a creature (``kind="creature"``)."""
    table: type[Dnd5eCharacterStateORM] | type[Dnd5eCreatureORM]
    if kind == "creature":
        table, key = Dnd5eCreatureORM, Dnd5eCreatureORM.creature_id
    else:
        table, key = Dnd5eCharacterStateORM, Dnd5eCharacterStateORM.sheet_id
    row = session.execute(
        sa.select(
            table.revision,
            table.package_uuid,
            table.release_version,
            table.projection_uuid,
            table.override_set_uuid,
        ).where(key == str(sheet_id))
    ).one_or_none()
    expected = (
        revision,
        str(binding.package_uuid),
        binding.release_version,
        str(binding.mechanical_projection_uuid),
        str(binding.override_set_uuid),
    )
    if row is None or tuple(row) != expected:
        raise StaleRevisionError(
            f"{kind} {sheet_id} changed after this turn read it; its work "
            "cannot commit"
        )


def story_revisions(
    session: Session, story_id: UUID
) -> frozenset[tuple[str, str, int]]:
    """Every character and creature of the story, with its revision: the
    snapshot a discovery scan's absences rest on (an aura holder, a
    turn-bounded effect). A subject that gained what the scan looked for moves
    its revision; a new subject changes membership (CRD Issue 15c)."""
    characters = session.execute(
        sa.select(
            Dnd5eCharacterStateORM.sheet_id, Dnd5eCharacterStateORM.revision
        ).where(Dnd5eCharacterStateORM.story_id == str(story_id))
    ).all()
    creatures = session.execute(
        sa.select(Dnd5eCreatureORM.creature_id, Dnd5eCreatureORM.revision).where(
            Dnd5eCreatureORM.story_id == str(story_id)
        )
    ).all()
    return frozenset(
        {("character", str(i), int(r)) for i, r in characters}
        | {("creature", str(i), int(r)) for i, r in creatures}
    )


def require_story_unchanged(
    session: Session, story_id: UUID, snapshot: frozenset[tuple[str, str, int]]
) -> None:
    """Refuse a commit whose discovery scans read a story that has since
    changed: any subject's revision or the set of subjects."""
    if story_revisions(session, story_id) != snapshot:
        raise StaleRevisionError(
            f"story {story_id}'s characters or creatures changed after this turn "
            "scanned them; its work cannot commit"
        )


def require_holdings_unchanged(
    session: Session, holder: Holder, items: tuple[ItemInstance, ...]
) -> None:
    """Refuse a commit computed against holdings that changed after the turn
    read them: an item gained, lost or transferred, or one whose revision
    moved (equipped, attuned, charges, quantity). A subject's state revision
    does not cover its holdings (CRD Issue 15c)."""
    now = {(i.item_id, i.revision) for i in items_held_by(session, holder)}
    if now != {(i.item_id, i.revision) for i in items}:
        raise StaleRevisionError(
            f"{holder.kind.value} {holder.holder_id}'s holdings changed after this "
            "turn read them; its work cannot commit"
        )


def _uses(session: Session, story_id: UUID, package: str, release: str) -> bool:
    """Whether the story uses (package, release): the same rule that decides
    which stories a change affects (:func:`shared_changes.affected_stories`)."""
    return str(story_id) in shared_changes.affected_stories(session, package, release)


def after_events(factory: sessionmaker[Session], story_id: UUID, *, now: str) -> None:
    """After a story's event resolved: activate what can, then adopt.

    Each held shared change on a package the story uses gets its own
    transaction; then the story's held adoptions are processed in another.
    A change that still finds affected events simply stays held.
    """
    with factory() as session:
        held = [
            change_id
            for change_id, pkg, release in session.execute(
                sa.select(
                    SharedRuleChangeORM.change_id,
                    SharedRuleChangeORM.package_uuid,
                    SharedRuleChangeORM.release_version,
                )
                .where(
                    SharedRuleChangeORM.status == shared_changes.ChangeStatus.HELD.value
                )
                .order_by(SharedRuleChangeORM.requested_at)
            )
            if _uses(session, story_id, pkg, release)
        ]
    for change_id in held:
        with factory() as session, session.begin():
            shared_changes.activate(session, change_id, now=now)
    with factory() as session, session.begin():
        adoption.process_held(session, story_id, now=now)


class RpgTurnHold:
    """The durable in-flight marker and post-turn processing for RPG turns."""

    def __init__(
        self, factory: sessionmaker[Session], clock: Callable[[], str]
    ) -> None:
        self._factory = factory
        self._clock = clock

    def acquire(self, story_id: UUID) -> str:
        return leases.acquire(self._factory, story_id, now=self._clock())

    def recheck(self, session: Session, character: TurnSubject) -> None:
        """The commit-time recheck: refuse work computed against a superseded
        revision or binding (see :func:`require_unchanged`)."""
        if isinstance(character, TurnCreature):
            require_unchanged(
                session,
                character.subject_id,
                character.stored.revision,
                character.stored.binding,
                kind="creature",
            )
            holder = Holder(HolderKind.CREATURE, character.subject_id)
        else:
            require_unchanged(
                session,
                character.sheet_id,
                character.stored.revision,
                character.stored.binding,
            )
            holder = Holder(HolderKind.CHARACTER, character.sheet_id)
        require_holdings_unchanged(session, holder, character.items)

    def finish(self, story_id: UUID, lease_id: str) -> None:
        """Release the lease (idempotent), then process what it held back.

        Post-turn processing never changes the turn's outcome: a failure is
        logged and the held change or adoption stays visibly held, to be
        processed again after the story's next event.
        """
        leases.release_committed(self._factory, lease_id)
        try:
            after_events(self._factory, story_id, now=self._clock())
        except Exception:  # noqa: BLE001
            _log.exception("post-turn hold processing failed for story %s", story_id)
