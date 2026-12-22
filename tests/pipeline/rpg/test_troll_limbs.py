"""CRD Issue 15d (#231 M1): the Troll's Loathsome Limbs (``monsters-A-Z.md``
:17246), executed on C26's recorded ``creature_limb_severance`` (schema 38).

Every positive case reads the trait from the selected release (recorded
C26), nothing patched; the shape refusals change the recorded fact on a copy
of that release. Recorded C25, from its committed file, types no such fact:
there the prose hold stands and nothing of the lifecycle runs (the negative
control).
"""

from __future__ import annotations

import dataclasses
import json
from functools import cache
from typing import Any
from uuid import uuid4

import pytest

from afterworlds.ingestion.mechanical.oracle import (
    COMMITTED_ORACLE_DIR,
    load_accepted_inputs,
)
from afterworlds.ingestion.mechanical.representation import (
    ConditionKind,
    CreatureLimbSeveranceFact,
    DamageType,
    RecurrenceBoundary,
)
from afterworlds.models.dnd5e_state import (
    ActiveTurn,
    ConditionInstance,
    DeathState,
    Encounter,
    HitPoints,
    InitiativeEntry,
    SubjectReference,
    TurnCoordination,
    TurnSlashing,
)
from afterworlds.models.enums import ConditionVisibility
from afterworlds.models.rpg import (
    CreatedCreature,
    ResolvedAdjudicationRecord,
    RollProposal,
    RollVisibility,
    SheetEffect,
    SubjectRef,
)
from afterworlds.pipeline.rpg import damage, prose_holds, troll_limbs
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    RefusalKind,
    certify_template,
)
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.coordination import AppliedEdge, EdgeRefused
from afterworlds.services.dnd5e_state.effects import apply_effects
from afterworlds.services.dnd5e_state.turn import TurnCreature, with_effects
from tests.pipeline.rpg.test_weapon_attacks import _attacker, _creature
from tests.services.dnd5e_state.builders import index_for

TROLL = "monsters.troll.troll"
LIMB = "monsters.troll.troll_limb"
SLASHING, FIRE = DamageType.SLASHING, DamageType.FIRE
CONTRACT = troll_limbs.Severance(
    template=TROLL,
    component="traits",
    entry="Loathsome Limbs",
    damage_type=SLASHING,
    threshold=15,
    becomes=LIMB,
    exhaustion_per_limb=1,
    uses=4,
)


@pytest.fixture
def typed() -> None:
    """The selected release (recorded C26) types the trait with the contract's
    values: read from the binding, nothing patched."""
    assert troll_limbs.severance(_troll()) == CONTRACT


def _troll(current: int = 94, **state: Any) -> TurnCreature:
    base = _creature(template=TROLL, hp=94)
    updated = base.stored.state.model_copy(
        update={
            "hit_points": HitPoints(current=current, maximum=94, temporary=0),
            "usage_counters": (),
            **state,
        }
    )
    return dataclasses.replace(
        base, stored=dataclasses.replace(base.stored, state=updated)
    )


def _ref(subject: TurnCreature) -> SubjectReference:
    return SubjectReference(kind="creature", subject_id=subject.subject_id)


def _doc(instance: int | None) -> TurnCoordination:
    active = (
        None
        if instance is None
        else ActiveTurn(
            subject=SubjectReference(kind="character", subject_id=uuid4()),
            instance=instance,
        )
    )
    return TurnCoordination(active=active, next_instance=(instance or 0) + 1)


def _hit(
    troll: TurnCreature, amount: int, instance: int | None, kind: DamageType = SLASHING
) -> TurnCreature:
    """*troll* after a hit landing in turn *instance*, stamped as the Turn
    stamps it."""
    taken = damage.take_damage(troll, amount, kind, critical=False)
    key = ("creature", str(troll.subject_id))
    effects = troll_limbs.stamp(taken.effects, _doc(instance), {key: troll})
    return with_effects(troll, list(effects))


def _tally(troll: TurnCreature) -> TurnSlashing | None:
    return troll.stored.state.turn_slashing


# ---------------------------------------------------------------------------
# The reader
# ---------------------------------------------------------------------------


def _typing(troll: TurnCreature, **change: Any) -> TurnCreature:
    """*troll* bound to a copy of the selected release whose recorded
    Loathsome Limbs fact has *change*: a shape C26 does not record."""
    index = troll.index
    assert index is not None
    record = index.record(TROLL)
    assert record is not None
    components = tuple(
        dataclasses.replace(
            c,
            facts=tuple(
                (
                    dataclasses.replace(f, fact=dataclasses.replace(f.fact, **change))
                    if isinstance(f.fact, CreatureLimbSeveranceFact)
                    else f
                )
                for f in c.facts
            ),
        )
        for c in record.components
    )
    records = {
        **index.records,
        TROLL: dataclasses.replace(record, components=components),
    }
    return dataclasses.replace(troll, index=dataclasses.replace(index, records=records))


C25_ORACLE = "srd-5-2-1-corpus-8781d4e0-a3b-c25.json"
C25_PROJECTION = "bca371d8-c6cb-56de-a846-c5a08bf1e119"


@cache
def c25_index() -> AuthorityIndex:
    """Recorded C25 from its committed file, under the projection it derives:
    nothing injected. It types no Loathsome Limbs (the negative control)."""
    index = index_for(load_accepted_inputs(COMMITTED_ORACLE_DIR / C25_ORACLE))
    assert str(index.binding.mechanical_projection_uuid) == C25_PROJECTION
    return index


def _c25_troll(current: int = 94) -> TurnCreature:
    return dataclasses.replace(_troll(current), index=c25_index())


def test_c25_types_no_severance_so_the_prose_hold_stands() -> None:
    troll = _c25_troll(80)
    assert troll_limbs.severance(troll) is None
    with pytest.raises(AdjudicationRefusal, match="Loathsome Limbs"):
        damage.preflight(troll, SLASHING, most=11)


def test_the_reader_takes_the_contracts_values() -> None:
    found = troll_limbs.severance(_troll())
    assert found is not None
    assert (found.threshold, found.damage_type, found.becomes, found.uses) == (
        15,
        SLASHING,
        LIMB,
        4,
    )
    assert troll_limbs.severance(_creature(template=LIMB)) is None


@pytest.mark.parametrize(
    "change",
    [
        {"at": RecurrenceBoundary.START_OF_TURN},
        {"on_any_turn": False},
        {"limbs_per_trigger": 2},
        {"becomes": "monsters.nothing"},
    ],
)
def test_a_shape_not_executed_refuses_before_any_die(change: dict[str, Any]) -> None:
    troll = _typing(_troll(), **change)
    with pytest.raises(AdjudicationRefusal, match="not executed here"):
        damage.preflight(troll, SLASHING, most=11)


# ---------------------------------------------------------------------------
# The tally
# ---------------------------------------------------------------------------


@pytest.mark.usefixtures("typed")
def test_a_damaged_troll_takes_slashing_with_no_hold() -> None:
    """The AC1 over-hold: a damaged troll's Slashing, and one of 15 or more,
    now rolls; the turn's end decides."""
    damage.preflight(_troll(40), SLASHING, most=30)


@pytest.mark.usefixtures("typed")
def test_slashing_accumulates_across_hits_in_one_turn_and_resets_in_another() -> None:
    troll = _hit(_hit(_troll(), 7, instance=3), 8, instance=3)
    assert _tally(troll) == TurnSlashing(instance=3, taken=15)
    troll = _hit(troll, 4, instance=4)
    assert _tally(troll) == TurnSlashing(instance=4, taken=4)


@pytest.mark.usefixtures("typed")
def test_only_the_slashing_part_counts_and_after_its_responses() -> None:
    troll = _troll()
    taken = damage.take_damage(troll, 6, SLASHING, critical=False, more=((9, FIRE),))
    [tally] = [e for e in taken.effects if e.target == "turn_slashing"]
    assert json.loads(tally.value_json) == {"taken": 6}
    assert damage.take_damage(troll, 9, FIRE, critical=False).effects[-1].target != (
        "turn_slashing"
    )


@pytest.mark.usefixtures("typed")
def test_slashing_absorbed_by_temporary_hit_points_was_still_taken() -> None:
    troll = _troll()
    state = troll.stored.state.model_copy(
        update={"hit_points": HitPoints(current=94, maximum=94, temporary=20)}
    )
    troll = dataclasses.replace(
        troll, stored=dataclasses.replace(troll.stored, state=state)
    )
    after = _hit(troll, 16, instance=2)
    assert _tally(after) == TurnSlashing(instance=2, taken=16)


@pytest.mark.usefixtures("typed")
def test_damage_with_no_turn_active_is_during_no_turn() -> None:
    troll = _hit(_troll(30), 20, instance=None)
    assert _tally(troll) == TurnSlashing(instance=0, taken=20)
    assert troll_limbs.at_turn_end([troll], 1) == []


def test_an_unstamped_tally_never_lands() -> None:
    troll = _troll()
    raw = SheetEffect(
        target="turn_slashing",
        operation="set",
        value_json=json.dumps({"taken": 9}),
        subject_kind="creature",
        subject_id=troll.subject_id,
    )
    with pytest.raises(ValueError):
        apply_effects(troll.stored.state, (raw,))


# ---------------------------------------------------------------------------
# The end of a turn
# ---------------------------------------------------------------------------


def _ended(troll: TurnCreature, instance: int) -> tuple[TurnCreature, list[Any]]:
    severed = troll_limbs.at_turn_end([troll], instance)
    effects = [e for s in severed for e in s.effects]
    return with_effects(troll, effects), severed


def _limb_exhaustion(troll: TurnCreature) -> int:
    return sum(
        c.level or 0
        for c in troll.stored.state.conditions or ()
        if c.condition is ConditionKind.EXHAUSTION
    )


@pytest.mark.usefixtures("typed")
def test_a_bloodied_troll_ending_a_turn_with_15_slashing_loses_a_limb() -> None:
    troll = _hit(_hit(_troll(52), 7, instance=5), 8, instance=5)  # 37: Bloodied
    after, [severed] = _ended(troll, 5)
    assert _limb_exhaustion(after) == 1
    [counter] = after.stored.state.usage_counters or ()
    assert (counter.counter_id, counter.expended, counter.maximum) == (
        f"{TROLL}/Loathsome Limbs",
        1,
        4,
    )
    state = json.loads(severed.created.state_json)
    assert state["template_record_key"] == LIMB
    hp = state["hit_points"]
    assert (hp["current"], hp["maximum"], hp["temporary"]) == (14, 14, 0)
    assert severed.created.creator.subject_id == troll.subject_id
    assert severed.record["slashing_taken"] == 15
    assert severed.record["uses_left"] == 3


@pytest.mark.usefixtures("typed")
@pytest.mark.parametrize(
    ("current", "hits", "end", "why"),
    [
        (60, (7, 7), 5, "14 Slashing"),
        (80, (15,), 5, "not Bloodied (79 of 94)"),
        (52, (15,), 6, "the tally is another turn's"),
    ],
)
def test_no_limb_is_severed_otherwise(
    current: int, hits: tuple[int, ...], end: int, why: str
) -> None:
    troll = _troll(current)
    for amount in hits:
        troll = _hit(troll, amount, instance=5)
    assert troll_limbs.at_turn_end([troll], end) == [], why


@pytest.mark.usefixtures("typed")
def test_bloodied_at_the_end_counts_whatever_it_was_when_hit() -> None:
    """15 Slashing taken at full Hit Points, then other damage leaves it
    Bloodied before the turn ends."""
    troll = _hit(_troll(), 15, instance=5)
    troll = _hit(troll, 40, instance=5, kind=FIRE)
    _, severed = _ended(troll, 5)
    assert len(severed) == 1


@pytest.mark.usefixtures("typed")
def test_healed_out_of_bloodied_before_the_end_keeps_its_limb() -> None:
    troll = _hit(_troll(50), 15, instance=5)  # 35
    healed = with_effects(
        troll,
        [
            SheetEffect(
                target="current_hp",
                operation="set",
                value_json="60",
                subject_kind="creature",
                subject_id=troll.subject_id,
            )
        ],
    )
    assert troll_limbs.at_turn_end([healed], 5) == []


@pytest.mark.usefixtures("typed")
def test_a_troll_at_0_is_bloodied_and_still_loses_a_limb() -> None:
    troll = _hit(_troll(10), 20, instance=5)
    assert troll.stored.state.hit_points.current == 0  # type: ignore[union-attr]
    assert not troll.stored.state.death_state.dead  # type: ignore[union-attr]
    assert len(troll_limbs.at_turn_end([troll], 5)) == 1


@pytest.mark.usefixtures("typed")
def test_a_dead_troll_loses_no_limb() -> None:
    troll = _hit(_troll(30), 20, instance=5)
    dead = troll.stored.state.model_copy(
        update={
            "death_state": DeathState(successes=0, failures=0, stable=False, dead=True)
        }
    )
    troll = dataclasses.replace(
        troll, stored=dataclasses.replace(troll.stored, state=dead)
    )
    assert troll_limbs.at_turn_end([troll], 5) == []


@pytest.mark.usefixtures("typed")
def test_four_a_day_then_nothing_and_exhaustion_counts_the_missing_limbs() -> None:
    troll = _troll(40)
    levels = []
    for turn in range(1, 6):
        troll = _hit(troll, 15, instance=turn)
        troll, severed = _ended(troll, turn)
        levels.append((len(severed), _limb_exhaustion(troll)))
    assert levels == [(1, 1), (1, 2), (1, 3), (1, 4), (0, 4)]


@pytest.mark.usefixtures("typed")
def test_a_troll_with_no_recorded_counters_records_them_on_its_first_use() -> None:
    troll = _hit(_troll(40, usage_counters=None), 15, instance=2)
    after, [_] = _ended(troll, 2)
    [counter] = after.stored.state.usage_counters or ()
    assert counter.expended == 1


@pytest.mark.usefixtures("typed")
def test_two_trolls_each_judged_on_their_own_tally() -> None:
    one = _hit(_troll(40), 15, instance=7)
    two = _hit(_troll(40), 9, instance=7)
    severed = troll_limbs.at_turn_end([one, two], 7)
    assert [s.record["troll"] for s in severed] == [str(one.subject_id)]


@pytest.mark.usefixtures("typed")
def test_exhaustion_6_by_severance_kills_no_troll_and_regrowth_lowers_it() -> None:
    """The Troll dies only as its Regeneration says (:17248), which
    supersedes Exhaustion 6's death (playing-the-game.md:105). Level 5 from
    elsewhere is a constructed state: no route gives a creature Exhaustion
    levels but this trait, which alone reaches 4."""
    worn = ConditionInstance(
        instance_id="march",
        condition=ConditionKind.EXHAUSTION,
        visibility=ConditionVisibility.VISIBLE,
        level=5,
    )
    weary = _troll(40, conditions=(worn,))
    after, [_] = _ended(_hit(weary, 15, instance=2), 2)
    assert _limb_exhaustion(after) == 6
    assert not after.stored.state.death_state.dead  # type: ignore[union-attr]
    effects, record = damage.regenerate(after)
    assert record is not None and record["limbs_regrown"] is True
    assert _limb_exhaustion(with_effects(after, list(effects))) == 5


# ---------------------------------------------------------------------------
# Regrowth
# ---------------------------------------------------------------------------


@pytest.mark.usefixtures("typed")
def test_regenerating_grows_the_limbs_back_and_ends_their_exhaustion() -> None:
    troll = _hit(_troll(40), 15, instance=2)
    troll, _ = _ended(troll, 2)
    effects, record = damage.regenerate(troll)
    after = with_effects(troll, list(effects))
    assert _limb_exhaustion(after) == 0
    assert record is not None and record["limbs_regrown"] is True


@pytest.mark.usefixtures("typed")
def test_suppressed_regeneration_regains_nothing_so_no_limb_regrows() -> None:
    troll = _hit(_troll(40), 15, instance=2)
    troll = _hit(troll, 3, instance=2, kind=FIRE)
    troll, _ = _ended(troll, 2)
    effects, record = damage.regenerate(troll)
    assert record is not None and record["result"] == "suppressed"
    assert _limb_exhaustion(with_effects(troll, list(effects))) == 1


# ---------------------------------------------------------------------------
# The edge, through the adapter
# ---------------------------------------------------------------------------


def _end_turn(
    subject: TurnCreature, document: TurnCoordination, *others: TurnCreature
) -> ResolvedAdjudicationRecord:
    proposal = RollProposal(
        check_label="Turn",
        subsystem_tag="turn",
        visibility=RollVisibility.SHOWN,
        operation="end_turn",
        subject=SubjectRef(kind="creature", subject_id=subject.subject_id),
    )
    subjects = {("creature", str(s.subject_id)): s for s in (subject, *others)}
    adapter = D20RulesSystemAdapter()
    adapter.require_supported(proposal, _attacker(), subjects, document)
    return adapter.resolve_roll(
        proposal, _attacker(), None, None, False, subjects, document  # type: ignore[arg-type]
    )


@pytest.mark.usefixtures("typed")
def test_another_creatures_turn_ending_severs_the_trolls_limb() -> None:
    wolf = _creature()
    troll = _hit(_troll(40), 16, instance=9)
    document = TurnCoordination(
        active=ActiveTurn(subject=_ref(wolf), instance=9), next_instance=10
    )
    record = _end_turn(wolf, document, troll)
    [made] = record.created
    assert made.creator.subject_id == troll.subject_id
    provenance = json.loads(record.modifiers_json)["loathsome_limbs"]
    assert provenance[0]["limb"] == str(made.subject.subject_id)
    assert {e.subject_id for e in record.sheet_effects} == {troll.subject_id}


@pytest.mark.usefixtures("typed")
def test_an_ordinary_turn_end_creates_nothing() -> None:
    wolf = _creature()
    troll = _hit(_troll(40), 9, instance=9)
    document = TurnCoordination(
        active=ActiveTurn(subject=_ref(wolf), instance=9), next_instance=10
    )
    assert _end_turn(wolf, document, troll).created == ()


# ---------------------------------------------------------------------------
# The limb's place in the order
# ---------------------------------------------------------------------------


def _fight(names: list[str], upcoming: int, round_: int) -> tuple[Any, dict[str, Any]]:
    refs = {n: SubjectReference(kind="creature", subject_id=uuid4()) for n in names}
    order = tuple(
        InitiativeEntry(subject=refs[n], total=20 - i) for i, n in enumerate(names)
    )
    document = TurnCoordination(
        encounter=Encounter(
            encounter_id=uuid4(), order=order, upcoming=upcoming, round=round_
        )
    )
    return document, refs


def _names(document: TurnCoordination, refs: dict[str, Any]) -> list[str]:
    back = {v: k for k, v in refs.items()}
    assert document.encounter is not None
    return [back.get(e.subject, "limb") for e in document.encounter.order]


def _limb() -> SubjectReference:
    return SubjectReference(kind="creature", subject_id=uuid4())


@pytest.mark.parametrize(
    ("upcoming", "round_", "after_upcoming", "after_round", "why"),
    [
        (2, 1, 2, 1, "the troll's own turn just ended: the limb is next"),
        (3, 1, 4, 1, "a later combatant's turn: the limb waits a round"),
        (1, 1, 1, 1, "before the troll's turn this round: after it"),
    ],
)
def test_the_limb_acts_immediately_after_the_troll(
    upcoming: int, round_: int, after_upcoming: int, after_round: int, why: str
) -> None:
    document, refs = _fight(["fighter", "troll", "wolf", "rogue"], upcoming, round_)
    placed, event = coordination.place_after(document, refs["troll"], _limb())
    assert _names(placed, refs) == ["fighter", "troll", "limb", "wolf", "rogue"], why
    assert placed.encounter is not None
    assert (placed.encounter.upcoming, placed.encounter.round) == (
        after_upcoming,
        after_round,
    ), why
    assert placed.encounter.order[2].total == placed.encounter.order[1].total
    assert event.kind == "placed_after"


def test_a_last_trolls_limb_acts_before_the_round_wraps() -> None:
    """The troll is last: its turn's start wrapped the round already."""
    document, refs = _fight(["fighter", "troll"], upcoming=0, round_=2)
    placed, _ = coordination.place_after(document, refs["troll"], _limb())
    assert placed.encounter is not None
    assert (placed.encounter.upcoming, placed.encounter.round) == (2, 1)
    assert _names(placed, refs) == ["fighter", "troll", "limb"]


def test_a_second_limb_follows_the_first() -> None:
    document, refs = _fight(["troll", "fighter"], upcoming=1, round_=1)
    first, second = _limb(), _limb()
    document, _ = coordination.place_after(document, refs["troll"], first)
    document, _ = coordination.place_after(document, refs["troll"], second)
    assert document.encounter is not None
    assert [e.subject for e in document.encounter.order][1:3] == [first, second]


def test_two_trolls_limbs_each_follow_their_own_troll() -> None:
    document, refs = _fight(["troll_a", "fighter", "troll_b"], upcoming=2, round_=1)
    a, b = _limb(), _limb()
    document, _ = coordination.place_after(document, refs["troll_a"], a)
    document, _ = coordination.place_after(document, refs["troll_b"], b)
    assert document.encounter is not None
    order = [e.subject for e in document.encounter.order]
    assert order == [refs["troll_a"], a, refs["fighter"], refs["troll_b"], b]


def test_a_creator_outside_the_order_or_no_fight_places_nothing() -> None:
    document, refs = _fight(["fighter", "wolf"], upcoming=1, round_=1)
    with pytest.raises(EdgeRefused):
        coordination.place_after(document, _limb(), _limb())
    made = CreatedCreature(
        subject=SubjectRef(kind="creature", subject_id=uuid4()),
        name="limb",
        creator=SubjectRef(kind="creature", subject_id=uuid4()),
        story_id=uuid4(),
        binding_json="{}",
        state_json="{}",
    )
    record = ResolvedAdjudicationRecord(
        check_label="Turn",
        visibility=RollVisibility.SHOWN,
        expression="",
        raw_rolls=(),
        modifiers_json="{}",
        total=0,
        outcome="undetermined",
        sheet_effects=(),
        source="ai",
        gm_cheating_at_roll=False,
        created=(made,),
    )
    assert troll_limbs.place(document, record) == (document, [])
    assert troll_limbs.place(TurnCoordination(), record) == (TurnCoordination(), [])


def test_the_placement_replays_from_the_log() -> None:
    troll, fighter = _limb(), _limb()
    order = (
        InitiativeEntry(subject=fighter, total=15),
        InitiativeEntry(subject=troll, total=11),
    )
    events: list[tuple[str, AppliedEdge]] = []
    document = TurnCoordination()
    document, e = coordination.start_encounter(document, order, encounter_id=uuid4())
    events.append(("t1", e))
    for who in (fighter, troll):
        document, e = coordination.apply_edge(
            document, "begin", who, begun_this_turn=False
        )
        events.append((str(uuid4()), e))
        if who == troll:
            document, e = coordination.place_after(document, troll, _limb())
            events.append(("tx", e))
        document, e = coordination.apply_edge(
            document, "end", who, begun_this_turn=False
        )
        events.append(("tx", e))
    assert coordination.replay(events) == document
    assert document.encounter is not None
    assert document.encounter.upcoming == 2  # the limb is next


# ---------------------------------------------------------------------------
# Certification: the Troll's template and the template its limb becomes
# ---------------------------------------------------------------------------


def _reindexed(troll: TurnCreature, index: Any) -> TurnCreature:
    return dataclasses.replace(troll, index=index)


def _overriding(troll: TurnCreature, how: str) -> TurnCreature:
    """*troll* under a binding an override touched, as *how* names."""
    index = troll.index
    assert index is not None
    if how == "troll_record":
        return _reindexed(
            troll, dataclasses.replace(index, overridden=index.overridden | {TROLL})
        )
    if how == "limb_record":
        return _reindexed(
            troll, dataclasses.replace(index, overridden=index.overridden | {LIMB})
        )
    assert how == "troll_component"
    record = index.records[TROLL]
    components = tuple(
        (
            dataclasses.replace(c, supplied_by_override_id="house-rule")
            if c.semantic_key == "traits"
            else c
        )
        for c in record.components
    )
    records = dict(index.records)
    records[TROLL] = dataclasses.replace(record, components=components)
    return _reindexed(troll, dataclasses.replace(index, records=records))


@pytest.mark.usefixtures("typed")
def test_the_severance_records_the_certified_troll_and_limb_digests() -> None:
    troll = _hit(_troll(40), 15, instance=3)
    [severed] = troll_limbs.at_turn_end([troll], 3)
    assert troll.index is not None
    assert severed.record["authorities"] == {
        f"creature:{troll.subject_id}": certify_template(troll.index, TROLL),
        f"source:{LIMB}": certify_template(troll.index, LIMB),
    }
    # The mapper handoff: in the troll's space, as map refs name creatures.
    assert severed.record["in_space_of"] == f"creature:{troll.subject_id}"
    assert severed.record["token"] is None


@pytest.mark.usefixtures("typed")
@pytest.mark.parametrize("how", ["troll_record", "limb_record", "troll_component"])
def test_an_overridden_troll_or_limb_refuses_either_edge_before_any_die(
    how: str,
) -> None:
    troll = _overriding(_hit(_troll(40), 15, instance=9), how)
    wolf = _creature()
    document = TurnCoordination(
        active=ActiveTurn(subject=_ref(wolf), instance=9), next_instance=10
    )
    adapter = D20RulesSystemAdapter()
    subjects = {("creature", str(s.subject_id)): s for s in (wolf, troll)}
    for operation, subject in (("end_turn", wolf), ("begin_turn", troll)):
        proposal = RollProposal(
            check_label="Turn",
            subsystem_tag="turn",
            visibility=RollVisibility.SHOWN,
            operation=operation,
            subject=SubjectRef(kind="creature", subject_id=subject.subject_id),
        )
        with pytest.raises(AdjudicationRefusal) as caught:
            adapter.require_supported(proposal, _attacker(), subjects, document)
        assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


@pytest.mark.usefixtures("typed")
def test_an_unrelated_override_leaves_the_lifecycle_certified() -> None:
    troll = _hit(_troll(40), 15, instance=9)
    assert troll.index is not None
    other = "monsters.hell_hound.hell_hound"
    troll = _reindexed(
        troll,
        dataclasses.replace(troll.index, overridden=troll.index.overridden | {other}),
    )
    troll_limbs.check_end([troll], 9)
    assert len(troll_limbs.at_turn_end([troll], 9)) == 1


def test_an_untyped_troll_certifies_nothing_and_keeps_the_hold() -> None:
    """Recorded C25 types no trait: no limb lifecycle to certify, so another
    creature's turn ends untouched beside its Troll, overridden or not (no
    new refusal), and the prose hold still refuses the Troll's Slashing."""
    troll = _hit(_c25_troll(40), 16, instance=9, kind=FIRE)
    assert troll_limbs.authorities(troll) == {}
    wolf = _creature()
    document = TurnCoordination(
        active=ActiveTurn(subject=_ref(wolf), instance=9), next_instance=10
    )
    index = c25_index()
    overridden = dataclasses.replace(
        troll, index=dataclasses.replace(index, overridden=index.overridden | {TROLL})
    )
    for holder in (troll, overridden):
        troll_limbs.check_end([holder], 9, {("creature", str(holder.subject_id))})
        record = _end_turn(wolf, document, holder)
        assert record.created == ()
        assert "loathsome_limbs" not in json.loads(record.modifiers_json)
    with pytest.raises(AdjudicationRefusal, match="Loathsome Limbs"):
        damage.preflight(troll, SLASHING, most=11)


@pytest.mark.usefixtures("typed")
def test_the_regeneration_that_regrows_records_the_same_digests() -> None:
    troll = _hit(_troll(40), 15, instance=2)
    troll, _ = _ended(troll, 2)
    _, record = damage.regenerate(troll)
    assert record is not None and record["limbs_regrown"] is True
    assert record["authorities"] == troll_limbs.authorities(troll)
    with pytest.raises(AdjudicationRefusal):
        damage.regenerate(_overriding(troll, "limb_record"))


# ---------------------------------------------------------------------------
# Exhaustion's D20 penalty: a limb lost, Regeneration suppressed, regrown
# ---------------------------------------------------------------------------


def _rend(troll: TurnCreature) -> dict[str, Any]:
    """The Troll's Rend at a Wizard: its provenance."""
    from tests.pipeline.rpg.test_creature_attacks import _bite
    from tests.pipeline.rpg.test_weapon_attacks import _dice

    wizard = _attacker()
    record = D20RulesSystemAdapter().resolve_roll(
        _bite(troll, wizard, entry="Rend"),
        wizard,
        None,
        _dice((10,), (3, 3)),
        False,
        {("creature", str(troll.subject_id)): troll},
    )
    return dict(json.loads(record.modifiers_json))


def _begin(troll: TurnCreature) -> TurnCreature:
    proposal = RollProposal(
        check_label="Turn",
        subsystem_tag="turn",
        visibility=RollVisibility.SHOWN,
        operation="begin_turn",
        subject=SubjectRef(kind="creature", subject_id=troll.subject_id),
    )
    subjects = {("creature", str(troll.subject_id)): troll}
    document = TurnCoordination(next_instance=4)
    adapter = D20RulesSystemAdapter()
    adapter.require_supported(proposal, _attacker(), subjects, document)
    record = adapter.resolve_roll(
        proposal, _attacker(), None, None, False, subjects, document  # type: ignore[arg-type]
    )
    return with_effects(troll, list(record.sheet_effects))


@pytest.mark.usefixtures("typed")
def test_a_limbless_troll_rolls_at_minus_2_until_its_limb_regrows() -> None:
    troll = _hit(_troll(40), 15, instance=2)
    troll = _hit(troll, 3, instance=2, kind=FIRE)  # Regeneration suppressed
    troll, [_] = _ended(troll, 2)
    unpenalized = _rend(_troll(40))
    assert "exhaustion" not in unpenalized
    # Its turn begins suppressed: no Hit Points, no limb, and its Rend is
    # one Exhaustion level (-2) down.
    troll = _begin(troll)
    assert _limb_exhaustion(troll) == 1
    assert _rend(troll)["exhaustion"] == -2
    # Rolled again on the same state (a retried Turn), the same -2: no
    # second level, nothing spent twice.
    assert _rend(troll)["exhaustion"] == -2
    assert _limb_exhaustion(troll) == 1
    # Its next turn regenerates: the limb regrows and the penalty is gone.
    troll = _begin(troll)
    assert _limb_exhaustion(troll) == 0
    assert "exhaustion" not in _rend(troll)


@pytest.mark.usefixtures("typed")
def test_a_tally_from_an_ended_fight_never_counts_in_the_next() -> None:
    """Turn instances never restart: a fight ended and another started, the
    first fight's tally is another turn's, so the new turn's end severs
    nothing until 15 Slashing lands in it."""
    troll = _troll(40)
    fighter = SubjectReference(kind="character", subject_id=uuid4())
    order = (
        InitiativeEntry(subject=fighter, total=15),
        InitiativeEntry(subject=_ref(troll), total=11),
    )
    document, _ = coordination.start_encounter(
        TurnCoordination(), order, encounter_id=uuid4()
    )
    document, _ = coordination.apply_edge(
        document, "begin", fighter, begun_this_turn=False
    )
    assert document.active is not None
    first = document.active.instance
    troll = _hit(troll, 15, instance=first)
    document, _ = coordination.apply_edge(
        document, "end", fighter, begun_this_turn=False
    )
    document, _ = coordination.end_encounter(document)
    document, _ = coordination.start_encounter(document, order, encounter_id=uuid4())
    document, _ = coordination.apply_edge(
        document, "begin", fighter, begun_this_turn=False
    )
    assert document.active is not None
    second = document.active.instance
    assert second > first
    assert troll_limbs.at_turn_end([troll], second) == []
    assert len(troll_limbs.at_turn_end([_hit(troll, 15, instance=second)], second)) == 1


# ---------------------------------------------------------------------------
# One Turn through the service: two Slashing hits, then the turn's end
# ---------------------------------------------------------------------------


def _maximum_dice() -> Any:
    """Every d20 a 20 (a Critical Hit) and every other die its maximum."""
    from unittest.mock import MagicMock

    from afterworlds.models.rpg import DiceResult

    def roll(expression: str) -> DiceResult:
        count, _, rest = expression.partition("d")
        sides = int("".join(c for c in rest if c.isdigit()) or 0)
        faces = (sides,) * int(count or 1)
        return DiceResult(expression=expression, raw_rolls=faces, chosen=sum(faces))

    dice = MagicMock()
    dice.roll.side_effect = roll
    return dice


def _two_scimitars_then_end(troll: TurnCreature) -> Any:
    """A Fighter 1's Scimitar attack and Light's extra attack with its other
    Scimitar on *troll*, then the end of its turn: one Turn, the real pass."""
    from afterworlds.models.enums import DiceHandling
    from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
    from tests.pipeline.rpg.test_adjudication_service import (
        _STORY_ID,
        _TURN_ID,
        _FakeProvider,
        _make_assembled,
        _make_session,
    )
    from tests.pipeline.rpg.test_fighting_style_play import _wielded
    from tests.pipeline.rpg.test_masteries import _fighter
    from tests.pipeline.rpg.test_turn_sequencing import actor_turn
    from tests.pipeline.rpg.test_weapon_attacks import _proposal, hands_for

    first, second = _wielded("weapons.scimitar"), _wielded("weapons.scimitar")
    fighter = _fighter(items=(first, second))
    hands = hands_for(first, second)
    proposals = [
        _proposal(troll, first, ability="dexterity", hands=hands),
        _proposal(troll, second, extra="light", ability="dexterity", hands=hands),
        RollProposal(
            check_label="Turn",
            subsystem_tag="turn",
            visibility=RollVisibility.SHOWN,
            operation="end_turn",
            subject=SubjectRef(kind="character", subject_id=fighter.subject_id),
        ),
    ]
    return RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        subject_loader=lambda _story, _ref: troll,
        coordination_loader=actor_turn(fighter),
        bounded_loader=lambda _story, _ref: [],
    ).adjudicate(
        _make_assembled(),
        _make_session(DiceHandling.AI_ROLLS),
        fighter,
        _maximum_dice(),
        provider=_FakeProvider(
            [p.model_dump(mode="json", exclude_none=True) for p in proposals]
        ),
        story_id=_STORY_ID,
        originating_turn_id=_TURN_ID,
    )


@pytest.mark.usefixtures("typed")
def test_two_slashing_hits_in_one_turn_add_up_and_its_end_severs() -> None:
    """Neither hit alone reaches 15; the second is no longer refused as a
    held trait judged on the Turn's state (``prose_holds.state_held``): each
    is tallied on the state it read, and the turn's end reads the sum."""
    troll = _troll(60)
    assert not prose_holds.state_held(troll, False)
    result = _two_scimitars_then_end(troll)
    hits = [
        json.loads(p.modifiers_json)["damage"]["rolled"] for p in result.proposals[:2]
    ]
    assert all(h < 15 for h in hits) and sum(hits) >= 15
    tallies = [
        json.loads(e.value_json)["taken"]
        for p in result.proposals[:2]
        for e in p.sheet_effects
        if e.target == "turn_slashing"
    ]
    assert tallies == [hits[0], sum(hits)]
    [made] = result.proposals[-1].created
    assert made.creator.subject_id == troll.subject_id
    severed = json.loads(result.proposals[-1].modifiers_json)["loathsome_limbs"]
    assert severed[0]["slashing_taken"] == sum(hits)


def test_an_untyped_troll_keeps_its_hold_on_a_second_hit() -> None:
    """Recorded C25: Loathsome Limbs untyped, so a later hit stays held."""
    assert prose_holds.state_held(_c25_troll(60), False)


# ---------------------------------------------------------------------------
# The end check reads only the holders this end can sever
# ---------------------------------------------------------------------------


@pytest.mark.usefixtures("typed")
def test_an_overridden_troll_this_turn_never_reached_blocks_no_ones_end() -> None:
    unhit = _overriding(_troll(40), "troll_record")
    other_turn = _overriding(_hit(_troll(40), 15, instance=3), "troll_record")
    troll_limbs.check_end([unhit, other_turn], 9)  # nothing to sever: no refusal
    for scoped in (
        lambda: troll_limbs.check_end(
            [unhit], 9, {("creature", str(unhit.subject_id))}
        ),
        lambda: troll_limbs.check_end(
            [_overriding(_hit(_troll(40), 15, instance=9), "troll_record")], 9
        ),
    ):
        with pytest.raises(AdjudicationRefusal) as caught:
            scoped()
        assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


@pytest.mark.usefixtures("typed")
def test_a_severance_the_preflight_did_not_foresee_is_certified_before_effects() -> (
    None
):
    """Bypass control: an overridden Troll the end check skipped, whose
    Slashing arrived anyway, refuses at the end before any effect exists."""
    troll_limbs.check_end([_overriding(_troll(40), "troll_record")], 9)
    struck = _overriding(_hit(_troll(40), 15, instance=9), "troll_record")
    with pytest.raises(AdjudicationRefusal) as caught:
        troll_limbs.at_turn_end([struck], 9)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION
