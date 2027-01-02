"""ORM for CRD Issue 2b D&D 5e character and continuing-creature state.

One authoritative state row per subject, holding the typed document
(:mod:`afterworlds.models.dnd5e_state`), an integer ``revision`` for
compare-and-swap writes, and the exact four-part Rules Package binding the
document is held under. Separate tables exist only where the database must
enforce a rule across subjects: one holder per item instance, creature
associations, binding history, adoption requests and in-flight turn leases.

References into the Rules Package are plain strings, never foreign keys
(CRD Issue 5a separation invariant).
"""

from __future__ import annotations

from typing import Any

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from afterworlds.persistence.orm.base import Base


class Dnd5eCharacterStateORM(Base):
    """The authoritative state of one character (FK to its sheet identity)."""

    __tablename__ = "dnd5e_character_states"

    sheet_id: Mapped[str] = mapped_column(
        sa.String(36),
        sa.ForeignKey("rpg_character_sheet_bases.sheet_id", ondelete="CASCADE"),
        primary_key=True,
    )
    story_id: Mapped[str] = mapped_column(
        sa.String(36),
        sa.ForeignKey("stories.story_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    revision: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    document: Mapped[dict[str, Any]] = mapped_column(sa.JSON, nullable=False)
    package_uuid: Mapped[str] = mapped_column(sa.String(36), nullable=False)
    release_version: Mapped[str] = mapped_column(sa.Text, nullable=False)
    projection_uuid: Mapped[str] = mapped_column(sa.String(36), nullable=False)
    override_set_uuid: Mapped[str] = mapped_column(sa.String(36), nullable=False)
    updated_at: Mapped[str] = mapped_column(sa.String(64), nullable=False)


class RpgPartyORM(Base):
    """A minimal party identity: a story-scoped name a creature can belong to.

    Membership, governance and gameplay are out of scope; a story is never
    treated as a party.
    """

    __tablename__ = "rpg_parties"

    party_id: Mapped[str] = mapped_column(sa.String(36), primary_key=True)
    story_id: Mapped[str] = mapped_column(
        sa.String(36),
        sa.ForeignKey("stories.story_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    label: Mapped[str] = mapped_column(sa.Text, nullable=False)
    #: The Rules Package whose current exact binding governs items the party
    #: holds; checked at every item operation, never cached as a binding.
    package_uuid: Mapped[str] = mapped_column(sa.String(36), nullable=False)
    created_at: Mapped[str] = mapped_column(sa.String(64), nullable=False)


class Dnd5eCreatureORM(Base):
    """A continuing creature's identity and authoritative state.

    Its own record, never nested in a character: an ended or absent
    association leaves it, its hit points and its conditions intact.
    """

    __tablename__ = "dnd5e_creatures"

    creature_id: Mapped[str] = mapped_column(sa.String(36), primary_key=True)
    story_id: Mapped[str] = mapped_column(
        sa.String(36),
        sa.ForeignKey("stories.story_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    display_name: Mapped[str] = mapped_column(sa.Text, nullable=False)
    created_at: Mapped[str] = mapped_column(sa.String(64), nullable=False)
    revision: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    document: Mapped[dict[str, Any]] = mapped_column(sa.JSON, nullable=False)
    package_uuid: Mapped[str] = mapped_column(sa.String(36), nullable=False)
    release_version: Mapped[str] = mapped_column(sa.Text, nullable=False)
    projection_uuid: Mapped[str] = mapped_column(sa.String(36), nullable=False)
    override_set_uuid: Mapped[str] = mapped_column(sa.String(36), nullable=False)
    updated_at: Mapped[str] = mapped_column(sa.String(64), nullable=False)


class Dnd5eCreatureAssociationORM(Base):
    """One relationship of a creature to a character or a party.

    Exactly one of ``character_id``/``party_id``. Several may be open at once
    (sharing); ending one sets ``ended_marker`` and changes nothing about the
    creature.
    """

    __tablename__ = "dnd5e_creature_associations"
    __table_args__ = (
        sa.CheckConstraint(
            "(character_id IS NULL) != (party_id IS NULL)",
            name="ck_dnd5e_creature_associations_one_target",
        ),
    )

    association_id: Mapped[str] = mapped_column(sa.String(36), primary_key=True)
    creature_id: Mapped[str] = mapped_column(
        sa.String(36),
        sa.ForeignKey("dnd5e_creatures.creature_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    kind: Mapped[str] = mapped_column(sa.String(32), nullable=False)
    character_id: Mapped[str | None] = mapped_column(
        sa.String(36),
        sa.ForeignKey("rpg_character_sheet_bases.sheet_id", ondelete="CASCADE"),
        nullable=True,
    )
    party_id: Mapped[str | None] = mapped_column(
        sa.String(36),
        sa.ForeignKey("rpg_parties.party_id", ondelete="CASCADE"),
        nullable=True,
    )
    started_at: Mapped[str] = mapped_column(sa.String(64), nullable=False)
    ended_at: Mapped[str | None] = mapped_column(sa.String(64), nullable=True)


class Dnd5eItemInstanceORM(Base):
    """One item instance with exactly one holder.

    Identity is an accepted record, optionally narrowed to one of its
    components. ``attuned_subject_id`` names the character or creature attuned
    to it, if any.
    """

    __tablename__ = "dnd5e_item_instances"
    __table_args__ = (
        sa.CheckConstraint(
            "(holder_character_id IS NOT NULL) + (holder_creature_id IS NOT NULL)"
            " + (holder_party_id IS NOT NULL) = 1",
            name="ck_dnd5e_item_instances_one_holder",
        ),
        sa.CheckConstraint("quantity >= 1", name="ck_dnd5e_item_instances_quantity"),
        sa.CheckConstraint(
            "charges_remaining IS NULL OR charges_remaining >= 0",
            name="ck_dnd5e_item_instances_charges",
        ),
    )

    item_id: Mapped[str] = mapped_column(sa.String(36), primary_key=True)
    story_id: Mapped[str] = mapped_column(
        sa.String(36),
        sa.ForeignKey("stories.story_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    record_key: Mapped[str] = mapped_column(sa.Text, nullable=False)
    component_key: Mapped[str | None] = mapped_column(sa.Text, nullable=True)
    #: The kind of a Gaming Set or Musical Instrument (CRD Issue 15c).
    tool_variant: Mapped[str | None] = mapped_column(sa.Text, nullable=True)
    quantity: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    holder_character_id: Mapped[str | None] = mapped_column(
        sa.String(36),
        sa.ForeignKey("rpg_character_sheet_bases.sheet_id", ondelete="CASCADE"),
        nullable=True,
    )
    holder_creature_id: Mapped[str | None] = mapped_column(
        sa.String(36),
        sa.ForeignKey("dnd5e_creatures.creature_id", ondelete="CASCADE"),
        nullable=True,
    )
    holder_party_id: Mapped[str | None] = mapped_column(
        sa.String(36),
        sa.ForeignKey("rpg_parties.party_id", ondelete="CASCADE"),
        nullable=True,
    )
    equipped: Mapped[bool] = mapped_column(sa.Boolean, nullable=False)
    attuned_subject_id: Mapped[str | None] = mapped_column(sa.String(36), nullable=True)
    charges_remaining: Mapped[int | None] = mapped_column(sa.Integer, nullable=True)
    #: An injury poison applied to this item (an accepted poison record).
    applied_poison_record_key: Mapped[str | None] = mapped_column(
        sa.Text, nullable=True
    )
    revision: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    created_at: Mapped[str] = mapped_column(sa.String(64), nullable=False)


class Dnd5eBindingHistoryORM(Base):
    """Append-only: every binding a subject has held, and why it changed."""

    __tablename__ = "dnd5e_binding_history"

    history_id: Mapped[str] = mapped_column(sa.String(36), primary_key=True)
    subject_kind: Mapped[str] = mapped_column(sa.String(16), nullable=False)
    subject_id: Mapped[str] = mapped_column(sa.String(36), nullable=False, index=True)
    story_id: Mapped[str] = mapped_column(
        sa.String(36),
        sa.ForeignKey("stories.story_id", ondelete="CASCADE"),
        nullable=False,
    )
    event: Mapped[str] = mapped_column(sa.String(16), nullable=False)
    package_uuid: Mapped[str] = mapped_column(sa.String(36), nullable=False)
    release_version: Mapped[str] = mapped_column(sa.Text, nullable=False)
    projection_uuid: Mapped[str] = mapped_column(sa.String(36), nullable=False)
    override_set_uuid: Mapped[str] = mapped_column(sa.String(36), nullable=False)
    state_revision: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    adoption_request_id: Mapped[str | None] = mapped_column(
        sa.String(36), nullable=True
    )
    recorded_at: Mapped[str] = mapped_column(sa.String(64), nullable=False)


class Dnd5eAdoptionRequestORM(Base):
    """One deliberate request to adopt an exact target binding.

    ``status``: ``held`` (waiting on an affected event or the referenced
    change), ``applied``, ``refused`` (with ``reason``) or ``withdrawn``.
    ``change_id`` names the shared change whose activation produces the target,
    when there is one; it is a plain string (Rules Package separation).
    """

    __tablename__ = "dnd5e_adoption_requests"

    request_id: Mapped[str] = mapped_column(sa.String(36), primary_key=True)
    subject_kind: Mapped[str] = mapped_column(sa.String(16), nullable=False)
    subject_id: Mapped[str] = mapped_column(sa.String(36), nullable=False, index=True)
    story_id: Mapped[str] = mapped_column(
        sa.String(36),
        sa.ForeignKey("stories.story_id", ondelete="CASCADE"),
        nullable=False,
    )
    from_package_uuid: Mapped[str] = mapped_column(sa.String(36), nullable=False)
    from_release_version: Mapped[str] = mapped_column(sa.Text, nullable=False)
    from_projection_uuid: Mapped[str] = mapped_column(sa.String(36), nullable=False)
    from_override_set_uuid: Mapped[str] = mapped_column(sa.String(36), nullable=False)
    target_package_uuid: Mapped[str] = mapped_column(sa.String(36), nullable=False)
    target_release_version: Mapped[str] = mapped_column(sa.Text, nullable=False)
    target_projection_uuid: Mapped[str] = mapped_column(sa.String(36), nullable=False)
    target_override_set_uuid: Mapped[str] = mapped_column(sa.String(36), nullable=False)
    change_id: Mapped[str | None] = mapped_column(sa.String(36), nullable=True)
    status: Mapped[str] = mapped_column(sa.String(16), nullable=False)
    reason: Mapped[str | None] = mapped_column(sa.Text, nullable=True)
    requested_at: Mapped[str] = mapped_column(sa.String(64), nullable=False)
    resolved_at: Mapped[str | None] = mapped_column(sa.String(64), nullable=True)


class RpgTurnLeaseORM(Base):
    """A durable marker that an adjudicating turn is in flight for a story.

    Written in its own committed transaction before the turn reads any
    subject binding, and deleted atomically with the turn's commit (or by its
    rollback cleanup). A shared rule change cannot activate while an affected
    story holds one.
    """

    __tablename__ = "rpg_turn_leases"

    lease_id: Mapped[str] = mapped_column(sa.String(36), primary_key=True)
    story_id: Mapped[str] = mapped_column(
        sa.String(36),
        sa.ForeignKey("stories.story_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    #: The process that owns the lease (see ``services.dnd5e_state.leases``).
    owner_id: Mapped[str] = mapped_column(sa.String(36), nullable=False)
    started_at: Mapped[str] = mapped_column(sa.String(64), nullable=False)


class RpgTurnCoordinationORM(Base):
    """A story's actor-turn coordination (CRD Issue 15c): whose turn is active
    and the next turn instance, as a typed document with a ``revision`` for
    compare-and-swap. It holds no hit points, conditions, effects or pending
    state; those stay on each subject's own state.
    """

    __tablename__ = "rpg_turn_coordination"

    story_id: Mapped[str] = mapped_column(
        sa.String(36),
        sa.ForeignKey("stories.story_id", ondelete="CASCADE"),
        primary_key=True,
    )
    revision: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    document: Mapped[dict[str, Any]] = mapped_column(sa.JSON, nullable=False)
    updated_at: Mapped[str] = mapped_column(sa.String(64), nullable=False)


class RpgTurnEdgeORM(Base):
    """Append-only: every actor-turn edge (``begin``/``end``), once-per-turn
    ``use`` and encounter event (``start_encounter``, ``end_encounter``,
    ``leave``, ``move``, ``reaction``, ``ready``; ADR-015b 15b-43, 15b-48;
    ``join``, CRD Issue 15d) a delivered Turn applied, in order.

    ``sequence`` is per story; ``coordination_revision`` is the revision the
    event was applied to; ``use_key`` names a use's source; ``payload`` holds
    an encounter event's order, distance or readied action. The coordination document is
    reconstructable by replaying these rows
    (:func:`afterworlds.services.dnd5e_state.coordination.replay`).
    """

    __tablename__ = "rpg_turn_edges"
    __table_args__ = (
        sa.UniqueConstraint("story_id", "sequence", name="uq_rpg_turn_edges_sequence"),
        sa.CheckConstraint(
            "kind IN ('begin', 'end', 'use', 'start_encounter', 'end_encounter',"
            " 'leave', 'move', 'reaction', 'ready', 'attacked', 'join',"
            " 'sunlight', 'placed_after', 'size')",
            name="ck_rpg_turn_edges_kind",
        ),
        sa.CheckConstraint(
            "(kind = 'use') = (use_key IS NOT NULL)", name="ck_rpg_turn_edges_use_key"
        ),
        sa.CheckConstraint(
            "(kind IN ('start_encounter', 'end_encounter', 'join', 'sunlight',"
            " 'size')) = (subject_kind IS NULL AND subject_id IS NULL)",
            name="ck_rpg_turn_edges_subject",
        ),
        sa.CheckConstraint(
            "(kind IN ('start_encounter', 'end_encounter', 'move', 'ready', 'join',"
            " 'sunlight', 'placed_after', 'size')) = (payload IS NOT NULL)",
            name="ck_rpg_turn_edges_payload",
        ),
    )

    edge_id: Mapped[str] = mapped_column(sa.String(36), primary_key=True)
    story_id: Mapped[str] = mapped_column(
        sa.String(36),
        sa.ForeignKey("stories.story_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    sequence: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    #: The delivered Turn that applied it (plain string, like the audit rows).
    turn_id: Mapped[str] = mapped_column(sa.String(36), nullable=False)
    kind: Mapped[str] = mapped_column(sa.String(16), nullable=False)
    subject_kind: Mapped[str | None] = mapped_column(sa.String(16), nullable=True)
    subject_id: Mapped[str | None] = mapped_column(sa.String(36), nullable=True)
    turn_instance: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    coordination_revision: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    use_key: Mapped[str | None] = mapped_column(sa.Text, nullable=True)
    payload: Mapped[dict[str, Any] | None] = mapped_column(
        sa.JSON(none_as_null=True), nullable=True
    )
    recorded_at: Mapped[str] = mapped_column(sa.String(64), nullable=False)


class RpgSheetCorrectionORM(Base):
    """Append-only: a sheet correction held for the GameMaster and its
    settlement (CRD Issue 15d, Owner ruling of 2026-12-07).

    ``held`` is the player's confirmed repair whose corrected Hit Point
    maximum a recorded reduction would leave at 0 or less; its ``payload``
    holds the evidence they supplied. ``settled`` is written by the delivered
    Turn (``turn_id``) in which the GameMaster verified the reduction; its
    ``payload`` holds the determination, its basis, and the Hit Point fields
    before and after. ``deferred`` is written by the delivered Turn in which
    the GameMaster found that the story's established facts verify nothing:
    the sheet is unchanged and the hold is released. ``sheet_revision`` is
    the revision the event was made against. A correction is waiting while
    the story's latest event is a ``held`` at the sheet's current revision.
    """

    __tablename__ = "rpg_sheet_corrections"
    __table_args__ = (
        sa.UniqueConstraint(
            "story_id", "sequence", name="uq_rpg_sheet_corrections_sequence"
        ),
        sa.CheckConstraint(
            "kind IN ('held', 'settled', 'deferred')",
            name="ck_rpg_sheet_corrections_kind",
        ),
        sa.CheckConstraint(
            "(kind = 'held') = (turn_id IS NULL)",
            name="ck_rpg_sheet_corrections_turn",
        ),
    )

    event_id: Mapped[str] = mapped_column(sa.String(36), primary_key=True)
    story_id: Mapped[str] = mapped_column(
        sa.String(36),
        sa.ForeignKey("stories.story_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    sheet_id: Mapped[str] = mapped_column(sa.String(36), nullable=False)
    sequence: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    kind: Mapped[str] = mapped_column(sa.String(8), nullable=False)
    sheet_revision: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    turn_id: Mapped[str | None] = mapped_column(sa.String(36), nullable=True)
    payload: Mapped[dict[str, Any]] = mapped_column(sa.JSON, nullable=False)
    recorded_at: Mapped[str] = mapped_column(sa.String(64), nullable=False)


class RpgSheetAdvancementORM(Base):
    """Append-only: Experience Points awarded and levels gained (CRD Issue
    15d, AC2).

    ``awarded`` is written by the delivered Turn (``turn_id``, unique, so a
    Turn awards at most once) in which the GameMaster awarded Experience
    Points; its ``payload`` holds the amount, the GameMaster's reason and the
    total before and after. ``pending`` is the player's committed request to
    roll their own Hit Point Die for the next level (``player_rolls``): the
    class, level and die, open until that level is gained. ``advanced`` is
    the player's confirmed gain of a level; its ``payload`` holds the class,
    the Hit Point evidence (a die the server rolled, a result the player
    reported against the open request, or the fixed value) and the fields
    the level changed, before and after. ``sheet_revision`` is the revision
    it was made against.
    """

    __tablename__ = "rpg_sheet_advancements"
    __table_args__ = (
        sa.UniqueConstraint(
            "story_id", "sequence", name="uq_rpg_sheet_advancements_sequence"
        ),
        # #231 M2 (migration 0063): one of each kind per sheet per Turn, so a
        # Turn credits the hero and each classed companion once.
        sa.UniqueConstraint(
            "turn_id", "sheet_id", "kind", name="uq_rpg_sheet_advancements_turn"
        ),
        sa.CheckConstraint(
            "kind IN ('awarded', 'pending', 'advanced')",
            name="ck_rpg_sheet_advancements_kind",
        ),
        sa.CheckConstraint(
            "(kind = 'awarded' AND turn_id IS NOT NULL)"
            " OR (kind = 'pending' AND turn_id IS NULL)"
            " OR kind = 'advanced'",
            name="ck_rpg_sheet_advancements_turn",
        ),
    )

    event_id: Mapped[str] = mapped_column(sa.String(36), primary_key=True)
    story_id: Mapped[str] = mapped_column(
        sa.String(36),
        sa.ForeignKey("stories.story_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    sheet_id: Mapped[str] = mapped_column(sa.String(36), nullable=False)
    sequence: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    kind: Mapped[str] = mapped_column(sa.String(8), nullable=False)
    sheet_revision: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    turn_id: Mapped[str | None] = mapped_column(sa.String(36), nullable=True)
    payload: Mapped[dict[str, Any]] = mapped_column(sa.JSON, nullable=False)
    recorded_at: Mapped[str] = mapped_column(sa.String(64), nullable=False)


class RpgCompanionEventORM(Base):
    """Append-only: a classed companion's registration (CRD Issue 15d, #231
    M2, OD-M2-1; migration ``0062``). ``bound`` is written by the delivered
    Turn in which the GameMaster bound the companion; its ``payload`` holds
    its party label and the GameMaster's recorded zero-Hit-Point treatment
    (``character`` or ``monster``, no default). ``released`` is written by
    the Turn that ended the registration; the sheet and its history stay.
    The open set is the sheets whose latest event is ``bound``. Product
    state beside the 2b document, never a field of it."""

    __tablename__ = "rpg_companion_events"
    __table_args__ = (
        sa.UniqueConstraint(
            "story_id", "sequence", name="uq_rpg_companion_events_sequence"
        ),
        sa.UniqueConstraint(
            "turn_id", "sheet_id", name="uq_rpg_companion_events_turn_sheet"
        ),
        sa.CheckConstraint(
            "kind IN ('bound', 'released')", name="ck_rpg_companion_events_kind"
        ),
    )

    event_id: Mapped[str] = mapped_column(sa.String(36), primary_key=True)
    story_id: Mapped[str] = mapped_column(
        sa.String(36),
        sa.ForeignKey("stories.story_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    sheet_id: Mapped[str] = mapped_column(sa.String(36), nullable=False)
    sequence: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    kind: Mapped[str] = mapped_column(sa.String(8), nullable=False)
    turn_id: Mapped[str] = mapped_column(sa.String(36), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(sa.JSON, nullable=False)
    recorded_at: Mapped[str] = mapped_column(sa.String(64), nullable=False)


class RpgCompanionCompletionORM(Base):
    """Append-only: the GameMaster's completion of an open classed
    companion's stored sheet (CRD Issue 15d, #231 M2; migration ``0065``),
    written by the delivered Turn that made it, in its transaction. Neither a
    registration (``rpg_companion_events``) nor a level
    (``rpg_sheet_advancements``). ``sheet_revision`` is the revision it was
    made on; ``payload`` holds the GameMaster's ``picks`` and ``reason``, the
    ``changes`` it recorded, and ``before`` / ``after``: each changed sheet
    field's value at that revision and at the next, so the sheet's change is
    reconstructable from it (CLAUDE.md invariant 11). GameMaster-private:
    no player surface reads it. One per companion per Turn, and one per
    revision of a sheet."""

    __tablename__ = "rpg_companion_completions"
    __table_args__ = (
        sa.UniqueConstraint(
            "story_id", "sequence", name="uq_rpg_companion_completions_sequence"
        ),
        sa.UniqueConstraint(
            "turn_id", "sheet_id", name="uq_rpg_companion_completions_turn_sheet"
        ),
        sa.UniqueConstraint(
            "sheet_id",
            "sheet_revision",
            name="uq_rpg_companion_completions_revision",
        ),
    )

    event_id: Mapped[str] = mapped_column(sa.String(36), primary_key=True)
    story_id: Mapped[str] = mapped_column(
        sa.String(36),
        sa.ForeignKey("stories.story_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    sheet_id: Mapped[str] = mapped_column(sa.String(36), nullable=False)
    sequence: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    sheet_revision: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    turn_id: Mapped[str] = mapped_column(sa.String(36), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(sa.JSON, nullable=False)
    recorded_at: Mapped[str] = mapped_column(sa.String(64), nullable=False)


class RpgCreatureRewardORM(Base):
    """Append-only: each creature whose printed Experience Points were paid
    (CRD Issue 15d C16), keyed by the creature, so a defeat pays once and a
    second payment fails here. No longer written: a row is that creature's
    first paid defeat (occurrence 0); a renewed threat after it is paid in
    ``rpg_xp_settlement_creatures``. Written with the ``awarded`` event
    (``event_id``) of the delivered Turn that paid it; ``evidence`` names the
    delivered record that proved the defeat, the template and its digest,
    and the binding the value was read under."""

    __tablename__ = "rpg_creature_rewards"

    creature_id: Mapped[str] = mapped_column(sa.String(36), primary_key=True)
    story_id: Mapped[str] = mapped_column(
        sa.String(36),
        sa.ForeignKey("stories.story_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    event_id: Mapped[str] = mapped_column(
        sa.String(36),
        sa.ForeignKey("rpg_sheet_advancements.event_id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    turn_id: Mapped[str] = mapped_column(sa.String(36), nullable=False)
    experience_points: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(sa.JSON, nullable=False)
    recorded_at: Mapped[str] = mapped_column(sa.String(64), nullable=False)


class RpgXpSettlementORM(Base):
    """Append-only: an encounter's Experience Points, pooled and divided
    (CRD Issue 15d, #231 policy B). One per encounter and one per delivered
    Turn. ``pool`` is the printed XP of the creatures the GameMaster named
    defeated and code proved, ``helpers`` the number of party members named,
    ``share`` the pool divided equally and rounded down once. ``payload`` is
    the private settlement record (schema 1, built by
    ``pipeline.rpg.encounter_rewards``): the reason, the encounter's edges and
    roster, each defeat with its outcome, rationale and evidence, each helper
    with its contribution, the unnamed combatants and the arithmetic. Never
    published to the player."""

    __tablename__ = "rpg_xp_settlements"
    __table_args__ = (
        sa.UniqueConstraint(
            "story_id", "encounter_id", name="uq_rpg_xp_settlements_encounter"
        ),
    )

    settlement_id: Mapped[str] = mapped_column(sa.String(36), primary_key=True)
    story_id: Mapped[str] = mapped_column(
        sa.String(36),
        sa.ForeignKey("stories.story_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    encounter_id: Mapped[str] = mapped_column(sa.String(36), nullable=False)
    turn_id: Mapped[str] = mapped_column(sa.String(36), nullable=False, unique=True)
    pool: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    helpers: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    share: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(sa.JSON, nullable=False)
    recorded_at: Mapped[str] = mapped_column(sa.String(64), nullable=False)


class RpgXpSettlementCreatureORM(Base):
    """Append-only: each defeat an encounter settlement paid for, keyed by
    the creature and its ``occurrence`` (0 for its first paid defeat, one
    more for each renewed threat after it; migration ``0060``), so a defeat
    pays once whichever settlement claims it; ``evidence`` names the
    delivered record that proved the defeat, the binding its printed value
    was read under and, for a renewal, the earlier defeat it follows."""

    __tablename__ = "rpg_xp_settlement_creatures"
    __table_args__ = (
        sa.UniqueConstraint(
            "settlement_id", "creature_id", name="uq_rpg_xp_settlement_creatures_one"
        ),
    )

    creature_id: Mapped[str] = mapped_column(
        sa.String(36), sa.ForeignKey("dnd5e_creatures.creature_id"), primary_key=True
    )
    occurrence: Mapped[int] = mapped_column(sa.Integer, primary_key=True)
    settlement_id: Mapped[str] = mapped_column(
        sa.String(36),
        sa.ForeignKey("rpg_xp_settlements.settlement_id"),
        nullable=False,
        index=True,
    )
    story_id: Mapped[str] = mapped_column(
        sa.String(36),
        sa.ForeignKey("stories.story_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    experience_points: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(sa.JSON, nullable=False)


class RpgXpShareORM(Base):
    """Append-only: one recipient's share of an encounter settlement, its
    durable destination. Exactly one of ``sheet_id`` (the story's character,
    whose sheet total moves with the ``awarded`` event ``event_id``) or
    ``creature_id`` (a stat-block companion: its share is kept here, by its
    identity, and moves nothing on its state)."""

    __tablename__ = "rpg_xp_shares"
    __table_args__ = (
        sa.CheckConstraint(
            "(sheet_id IS NULL) != (creature_id IS NULL)",
            name="ck_rpg_xp_shares_one_recipient",
        ),
        sa.CheckConstraint("experience_points >= 0", name="ck_rpg_xp_shares_amount"),
        sa.UniqueConstraint("settlement_id", "sheet_id", name="uq_rpg_xp_shares_sheet"),
        sa.UniqueConstraint(
            "settlement_id", "creature_id", name="uq_rpg_xp_shares_creature"
        ),
    )

    share_id: Mapped[str] = mapped_column(sa.String(36), primary_key=True)
    settlement_id: Mapped[str] = mapped_column(
        sa.String(36),
        sa.ForeignKey("rpg_xp_settlements.settlement_id"),
        nullable=False,
        index=True,
    )
    story_id: Mapped[str] = mapped_column(
        sa.String(36),
        sa.ForeignKey("stories.story_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    sheet_id: Mapped[str | None] = mapped_column(
        sa.String(36),
        sa.ForeignKey("rpg_character_sheet_bases.sheet_id"),
        nullable=True,
    )
    creature_id: Mapped[str | None] = mapped_column(
        sa.String(36), sa.ForeignKey("dnd5e_creatures.creature_id"), nullable=True
    )
    experience_points: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    event_id: Mapped[str | None] = mapped_column(
        sa.String(36),
        sa.ForeignKey("rpg_sheet_advancements.event_id"),
        nullable=True,
    )
