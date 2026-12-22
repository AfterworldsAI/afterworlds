"""Loathsome Limbs — CRD Issue 15d (#231 Milestone 1).

*"If the troll ends any turn Bloodied and took 15+ Slashing damage during
that turn, one of the troll's limbs is severed, falls into the troll's space,
and becomes a Troll Limb. The limb acts immediately after the troll's turn.
The troll has 1 Exhaustion level for each missing limb, and it grows
replacement limbs the next time it regains Hit Points."* (4/Day,
``monsters-A-Z.md``:17246.)

Executed where the bound release types the trait (C26's
``creature_limb_severance``, :func:`severance`); under a release that does
not, :func:`.prose_holds.refuse_limbs` keeps its hold.

* **The tally.** Each hit's Slashing taken, after its damage responses
  (temporary Hit Points still count: the damage was taken), is recorded on
  the holder as ``turn_slashing``: ``take_damage`` emits this hit's amount
  (:func:`slashing_effect`) and the Turn stamps it with the active turn and
  the tally already recorded for that turn (:func:`stamp`). A tally of
  another turn counts as none, so a turn of any creature, interrupted,
  retried or reloaded, reads only its own. With no turn active the damage is
  during no turn, and no turn's end can count it.
* **The end of any turn** (:func:`at_turn_end`): every holder read whose
  tally for the ending turn reaches the threshold, Bloodied (0 Hit Points
  included), alive, with a daily use left, loses one limb: a use is spent,
  its trait-sourced Exhaustion rises one level (its level is the missing
  limbs), and a Troll Limb is created in the Turn's transaction (record
  ``created``) and, in a tracked fight, enters the order immediately after
  the troll (``coordination.place_after``).
* **Regrowth** (:func:`regrown`): the next time it regains Hit Points the
  trait-sourced Exhaustion ends. The severed limbs stay.

A severance never kills: the Troll's Regeneration ("dies only if it starts
its turn with 0 Hit Points and doesn't regenerate", :17248) supersedes
Exhaustion's death (playing-the-game.md:105). Loathsome Limbs alone reaches
Exhaustion 4 (4/Day) and no other route gives a creature Exhaustion levels,
so level 6 is not reached in play; the regrowth would end the limbs' levels.
The limb's map token and Troll Spawn (24 hours) are not made.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from afterworlds.ingestion.mechanical.representation import (
    ConditionKind,
    CreatureEntryUsageFact,
    CreatureLimbSeveranceFact,
    DamageType,
    RecurrenceBoundary,
    UsageKind,
)
from afterworlds.models.dnd5e_state import (
    CreatureState,
    GrantSource,
    SubjectReference,
    TurnCoordination,
    UsageCounter,
)
from afterworlds.models.enums import ConditionVisibility
from afterworlds.models.rpg import (
    CreatedCreature,
    ResolvedAdjudicationRecord,
    SheetEffect,
    SubjectRef,
)
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    RefusalKind,
    certify_template,
)
from afterworlds.pipeline.rpg.defense import template as template_of
from afterworlds.pipeline.rpg.ids import new_uuid
from afterworlds.services.dnd5e_state.coordination import AppliedEdge, place_after
from afterworlds.services.dnd5e_state.turn import TurnCreature, TurnSubject

__all__ = [
    "Severance",
    "Severed",
    "at_turn_end",
    "authorities",
    "check_end",
    "create",
    "place",
    "regrown",
    "severance",
    "slashing_effect",
    "stamp",
]


@dataclass(frozen=True)
class Severance:
    """The typed trait, read from the holder's own binding."""

    template: str
    component: str
    entry: str
    damage_type: DamageType
    threshold: int
    becomes: str
    exhaustion_per_limb: int
    uses: int


@dataclass(frozen=True)
class Severed:
    """One limb an end of turn severed: the effects on the troll, the limb
    to create, and the provenance kept on the edge record."""

    effects: tuple[SheetEffect, ...]
    created: CreatedCreature
    record: dict[str, object]


def _refuse(detail: str) -> AdjudicationRefusal:
    return AdjudicationRefusal(RefusalKind.UNSUPPORTED_CAPABILITY, detail)


def authorities(subject: TurnSubject | None) -> dict[str, str]:
    """The certified digests a typed holder's limb lifecycle rests on: its
    own template (``creature:<id>``, as :func:`.defense.template_digests`
    keys it) and the template its limb becomes (``source:<key>``); ``{}``
    for a creature without the typed trait. An override that supplied,
    replaced or suppressed any part of either refuses (typed)."""
    found = severance(subject)
    if found is None:
        return {}
    assert isinstance(subject, TurnCreature) and subject.index is not None  # noqa: S101
    return {
        f"creature:{subject.subject_id}": certify_template(
            subject.index, template_of(subject)
        ),
        f"source:{found.becomes}": certify_template(subject.index, found.becomes),
    }


def severance(subject: TurnSubject | None) -> Severance | None:
    """*subject*'s typed Loathsome Limbs, or ``None`` when its binding types
    none (C25 and earlier: the prose hold stands). A shape not executed here
    refuses (typed), before any die where the preflight reads it."""
    if not isinstance(subject, TurnCreature) or subject.index is None:
        return None
    # Only whether the trait is typed is read here, uncertified, so an
    # untyped holder stays inert; :func:`authorities` certifies a typed one.
    template = subject.stored.state.template_record_key
    record = subject.index.record(template)
    components = record.components if record is not None else ()
    found = [
        (c.semantic_key, f.fact)
        for c in components
        for f in c.facts
        if isinstance(f.fact, CreatureLimbSeveranceFact)
    ]
    if not found:
        return None
    where = f"{template}/Loathsome Limbs"
    if len(found) != 1:
        raise _refuse(f"{where} is typed more than once")
    component, fact = found[0]
    usage = [
        f.fact
        for c in components
        if c.semantic_key == component
        for f in c.facts
        if isinstance(f.fact, CreatureEntryUsageFact)
        and (f.fact.entry, f.fact.section) == (fact.entry, fact.section)
    ]
    executed = (
        fact.at is RecurrenceBoundary.END_OF_TURN
        and fact.on_any_turn
        and fact.requires_bloodied
        and fact.limbs_per_trigger == 1
        and fact.placed_in_source_space
        and fact.regrows_on_next_hit_point_regain
        and fact.minimum_damage_during_turn > 0
        and fact.exhaustion_levels_per_missing_limb > 0
        and len(usage) == 1
        and usage[0].kind is UsageKind.PER_DAY
        and usage[0].uses is not None
        and usage[0].in_lair is None
        and not usage[0].forms
        and subject.index.record(fact.becomes) is not None
    )
    if not executed:
        raise _refuse(f"{where} is typed in a shape not executed here")
    assert usage[0].uses is not None  # noqa: S101 - checked above
    return Severance(
        template=template,
        component=component,
        entry=fact.entry,
        damage_type=fact.damage_type,
        threshold=fact.minimum_damage_during_turn,
        becomes=fact.becomes,
        exhaustion_per_limb=fact.exhaustion_levels_per_missing_limb,
        uses=usage[0].uses,
    )


def slashing_effect(
    target: TurnSubject, parts: Iterable[tuple[int, DamageType]]
) -> SheetEffect | None:
    """This hit's tally on a holder: what it took of the trait's damage type
    (*parts*: ``(taken, type)`` after responses), unstamped; ``None`` for
    anyone else or nothing taken. :func:`stamp` completes it."""
    found = severance(target)
    if found is None:
        return None
    taken = sum(amount for amount, kind in parts if kind is found.damage_type)
    if taken <= 0:
        return None
    return SheetEffect(
        target="turn_slashing",
        operation="set",
        value_json=json.dumps({"taken": taken}),
        subject_kind="creature",
        subject_id=target.subject_id,
    )


def stamp(
    effects: tuple[SheetEffect, ...],
    document: TurnCoordination | None,
    subjects: Mapping[tuple[str, str], TurnSubject],
) -> tuple[SheetEffect, ...]:
    """*effects* with each unstamped tally made whole: the turn *document*
    holds active (0: none) and the holder's tally for that turn so far, as
    *subjects* (the Turn's advanced state) record it, plus this hit's."""
    active = document.active if document is not None else None
    instance = active.instance if active is not None else 0
    totals: dict[UUID, int] = {}
    out: list[SheetEffect] = []
    for effect in effects:
        value = json.loads(effect.value_json)
        if effect.target != "turn_slashing" or "instance" in value:
            out.append(effect)
            continue
        holder = effect.subject_id
        assert holder is not None  # noqa: S101 - slashing_effect names it
        if holder not in totals:
            read = subjects.get(("creature", str(holder)))
            prior = (
                read.stored.state.turn_slashing
                if isinstance(read, TurnCreature)
                else None
            )
            totals[holder] = (
                prior.taken if prior is not None and prior.instance == instance else 0
            )
        totals[holder] += int(value["taken"])
        out.append(
            effect.model_copy(
                update={
                    "value_json": json.dumps(
                        {"instance": instance, "taken": totals[holder]}
                    )
                }
            )
        )
    return tuple(out)


def _instance_id(troll: TurnSubject) -> str:
    return f"loathsome_limbs:{troll.subject_id}"


def _exhaustion(troll: TurnSubject) -> tuple[int, int]:
    """The troll's trait-sourced Exhaustion level (its missing limbs), and
    every Exhaustion level it has."""
    mine = other = 0
    for c in troll.stored.state.conditions or ():
        if c.condition is ConditionKind.EXHAUSTION:
            if c.instance_id == _instance_id(troll):
                mine += c.level or 0
            else:
                other += c.level or 0
    return mine, mine + other


def _spent(troll: TurnCreature, found: Severance) -> int:
    counter_id = f"{found.template}/{found.entry}"
    return next(
        (
            c.expended
            for c in troll.stored.state.usage_counters or ()
            if c.counter_id == counter_id
        ),
        0,
    )


def check_end(
    subjects: Iterable[TurnSubject],
    instance: int,
    struck: Iterable[tuple[str, str]] = (),
) -> None:
    """Before any die of a Turn ending turn *instance*: read every holder's
    trait (a malformed typed one refuses), and certify (:func:`authorities`)
    each that this end can sever: one with Slashing recorded for *instance*,
    or among *struck*, the subjects the Turn's own damage reaches during it.
    An unrelated Troll, overridden or not, blocks no one's turn end; a
    severance that does trigger is certified again before its effects
    (:func:`at_turn_end`), so nothing outside this scope severs uncertified."""
    hit = set(struck)
    for subject in subjects:
        found = severance(subject)
        if found is None or instance < 1:
            continue
        tally = subject.stored.state.turn_slashing  # type: ignore[union-attr]
        recorded = tally is not None and tally.instance == instance and tally.taken
        if recorded or ("creature", str(subject.subject_id)) in hit:
            authorities(subject)


def at_turn_end(subjects: Iterable[TurnSubject], instance: int) -> list[Severed]:
    """The limbs the end of turn *instance* severs, holder by holder in the
    order read. *subjects*: the Turn's advanced state."""
    from afterworlds.pipeline.rpg.damage import bloodied

    out: list[Severed] = []
    for troll in subjects:
        found = severance(troll)
        if found is None or instance < 1:
            continue
        assert isinstance(troll, TurnCreature)  # noqa: S101 - severance read it
        state = troll.stored.state
        tally = state.turn_slashing
        death = state.death_state
        taken = tally.taken if tally is not None and tally.instance == instance else 0
        spent = _spent(troll, found)
        if (
            taken < found.threshold
            or (death is not None and death.dead)
            or not bloodied(troll)
            or spent >= found.uses
        ):
            continue
        # No death by Exhaustion: "The troll dies only if it starts its turn
        # with 0 Hit Points and doesn't regenerate" (:17248), an exception
        # that supersedes the general rule (playing-the-game.md:105).
        out.append(_sever(troll, found, taken, spent))
    return out


def _sever(troll: TurnCreature, found: Severance, taken: int, spent: int) -> Severed:
    subject: dict[str, Any] = {
        "subject_kind": "creature",
        "subject_id": troll.subject_id,
    }
    state = troll.stored.state
    effects: list[SheetEffect] = []
    if state.usage_counters is None:
        effects.append(
            SheetEffect(
                target="usage_counters", operation="set", value_json="[]", **subject
            )
        )
    counter = UsageCounter(
        counter_id=f"{found.template}/{found.entry}",
        source=GrantSource(record_key=found.template),
        maximum=found.uses,
        expended=spent + 1,
    )
    effects.append(
        SheetEffect(
            target="usage_counter",
            operation="set",
            value_json=counter.model_dump_json(),
            **subject,
        )
    )
    missing, _ = _exhaustion(troll)
    level = missing + found.exhaustion_per_limb
    if missing:
        effects.append(
            SheetEffect(
                target="conditions",
                operation="clear_condition",
                value_json=json.dumps({"instance_id": _instance_id(troll)}),
                **subject,
            )
        )
    effects.append(
        SheetEffect(
            target="conditions",
            operation="apply_condition",
            value_json=json.dumps(
                {
                    "instance_id": _instance_id(troll),
                    "condition": ConditionKind.EXHAUSTION.value,
                    "visibility": ConditionVisibility.VISIBLE.value,
                    "level": level,
                    "source": {
                        "record_key": found.template,
                        "component_key": found.component,
                    },
                }
            ),
            **subject,
        )
    )
    limb = _limb(troll, found)
    record: dict[str, object] = {
        "source": f"{found.template}/{found.entry}",
        "troll": str(troll.subject_id),
        "slashing_taken": taken,
        "limb": str(limb.subject.subject_id),
        "missing_limbs": level // max(1, found.exhaustion_per_limb),
        "uses_left": found.uses - spent - 1,
        # The mapper handoff: the limb falls into the troll's space, named as
        # map token refs name creatures; no token is placed for it (a story
        # token is bound to a combatant only by an encounter entry).
        "in_space_of": f"creature:{troll.subject_id}",
        "token": None,
        "authorities": authorities(troll),
    }
    return Severed(tuple(effects), limb, record)


def _limb(troll: TurnCreature, found: Severance) -> CreatedCreature:
    """The Troll Limb, from its stat block under the troll's binding: printed
    Hit Points, unharmed, treated as a monster, nothing spent. It rolls its
    own Initiative in a later fight (its stat block prints one)."""
    from afterworlds.ingestion.mechanical.representation import CreatureDefenseFact
    from afterworlds.models.dnd5e_state import (
        DeathState,
        HitPoints,
        ZeroHitPointTreatment,
    )
    from afterworlds.pipeline.rpg.defense import facts_of

    index = troll.index
    assert index is not None  # noqa: S101 - severance read it
    printed = [
        f for f in facts_of(index, found.becomes) if isinstance(f, CreatureDefenseFact)
    ]
    if len(printed) != 1:
        raise _refuse(f"{found.becomes} prints no single Hit Points line")
    hp = printed[0].hit_points
    state = CreatureState(
        template_record_key=found.becomes,
        hit_points=HitPoints(current=hp, maximum=hp, temporary=0),
        conditions=(),
        active_effects=(),
        hazards=(),
        usage_counters=(),
        death_state=DeathState(successes=0, failures=0, stable=False, dead=False),
        zero_hit_point_treatment=ZeroHitPointTreatment(subject="monster"),
    )
    return CreatedCreature(
        subject=SubjectRef(kind="creature", subject_id=new_uuid()),
        name=f"{troll.stored.display_name}'s severed limb"[:120],
        creator=SubjectRef(kind="creature", subject_id=troll.subject_id),
        story_id=troll.stored.story_id,
        binding_json=troll.stored.binding.model_dump_json(),
        state_json=state.model_dump_json(),
    )


def place(
    document: TurnCoordination, record: ResolvedAdjudicationRecord
) -> tuple[TurnCoordination, list[AppliedEdge]]:
    """*document* with each creature *record* created placed directly after
    its creator, where a fight is tracked and the creator is in its order
    (otherwise it enters a later fight as any creature does), and the
    events to log."""
    events: list[AppliedEdge] = []
    for made in record.created:
        encounter = document.encounter
        creator = SubjectReference(
            kind=made.creator.kind, subject_id=made.creator.subject_id
        )
        if encounter is None or creator not in {e.subject for e in encounter.order}:
            continue
        document, event = place_after(
            document,
            creator,
            SubjectReference(kind="creature", subject_id=made.subject.subject_id),
        )
        events.append(event)
    return document, events


def create(
    session: Session, records: Iterable[ResolvedAdjudicationRecord], *, now: str
) -> None:
    """Create, in the delivered Turn's transaction, every creature the
    delivered *records* brought into play, under the id each names. Raises
    when it exists already or the story's binding moved from its creator's,
    so the whole Turn rolls back."""
    from afterworlds.models.rules_package import RulesPackageBinding
    from afterworlds.services.dnd5e_state import service as state_service
    from afterworlds.services.dnd5e_state.errors import StaleRevisionError

    for record in records:
        for made in record.created:
            binding = RulesPackageBinding.model_validate_json(made.binding_json)
            created = state_service.create_creature(
                session,
                made.story_id,
                made.name,
                binding.package_uuid,
                CreatureState.model_validate_json(made.state_json),
                now=now,
                creature_id=made.subject.subject_id,
            )
            if created.binding != binding:
                raise StaleRevisionError(
                    f"the story's Rules Package binding moved from creature "
                    f"{made.creator.subject_id}'s; its severed limb cannot commit"
                )


def regrown(subject: TurnSubject, regained: int) -> tuple[SheetEffect, ...]:
    """Its missing limbs grow back as it regains *regained* Hit Points: the
    trait-sourced Exhaustion ends."""
    if regained <= 0 or not isinstance(subject, TurnCreature):
        return ()
    missing, _ = _exhaustion(subject)
    if not missing:
        return ()
    return (
        SheetEffect(
            target="conditions",
            operation="clear_condition",
            value_json=json.dumps({"instance_id": _instance_id(subject)}),
            subject_kind="creature",
            subject_id=subject.subject_id,
        ),
    )
