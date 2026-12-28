"""CRD Issue 15d (#231 M1, AC6): delivered-Turn witnesses for three proofs
that stood at the seam only (``issue-15d-srd-playability.md``, "No delivered
witness").

* **A creature's readied door** (issue #211 M2c; ADR-015b 15b-43, 15b-45,
  15b-50). The goblin readied shutting the gate for when anyone enters E8.
  Kael's walk through the gate sets it off: the real adjudication pass
  judges the GameMaster's ``close_door``, the announce Turn delivers the shut
  gate and the goblin's Reaction, and the action-resolution sequence asks
  whether he keeps going. The resume, a failed narration's rollback, its
  retry and a replay each leave exactly one Reaction taken.
* **A non-acting Orc threatened only by the sum of several operations**
  (``character-origins.md``:323). A Brown Bear's Bite and Claw on Grisha,
  who is not the acting character: neither alone can drop her, both
  together can, and her player can't be asked. The Turn refuses before any
  die and changes nothing.
* **An unseen charge the map contradicts** (#229; AC6 disclosure). The
  GameMaster runs a hidden rhinoceros 20 feet straight at the hero, then
  states its Gore followed no charge. The party is told the statement
  differs from the map, never the distance, squares, id or template.

Every Turn runs through the orchestrator with the real adjudication pass
(its provider scripted), the real spatial service on a stored scene, and
the story's store. The door and the Orc use ``test_reroll_turn._world``:
stored creatures and the real action-resolution sequence. The charge uses
``test_creature_move_turn``'s yard: an in-memory rhinoceros and no sequence
(nothing pauses). The planner, Writer and other passes are the rigs' fakes.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterator
from functools import partial
from typing import Any
from uuid import UUID, uuid4

import pytest

from afterworlds.mapper import coords, fixture
from afterworlds.mapper.models import Edge, Feature
from afterworlds.models.dnd5e_state import (
    CreatureState,
    DeathState,
    HitPoints,
    InitiativeEntry,
    ReadiedAction,
    ReadyResponse,
    ReadyTrigger,
    SubjectReference,
    ZeroHitPointTreatment,
)
from afterworlds.models.enums import RpgInteractionPhase
from afterworlds.models.rpg import MechanicalDecisionSubmission
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import disclosure
from afterworlds.pipeline.rpg.models import ActionResolutionError
from afterworlds.pipeline.rpg.reactions import ready_trigger_id
from afterworlds.pipeline.rpg.spatial_turn import DrawnRoute
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state import store as state_store
from tests.pipeline.orchestrator import test_reroll_turn as reroll
from tests.pipeline.orchestrator import test_spatial_turn as spatial
from tests.pipeline.orchestrator.test_encounter_movement import _kinds, _reader
from tests.pipeline.orchestrator.test_non_acting_orc_turn import (  # noqa: F401
    PUBLIC as ORC_PUBLIC,
)
from tests.pipeline.orchestrator.test_non_acting_orc_turn import (  # noqa: F401
    _coordination,
    _stored,
    grisha,
)
from tests.pipeline.orchestrator.test_reroll_turn import (  # noqa: F401 (fixture)
    _audit,
    _delivered,
    _World,
    faces,
)
from tests.pipeline.rpg.test_reactions import GOBLIN_TEMPLATE

# ---------------------------------------------------------------------------
# A creature's readied door, adjudicated and resumed
# ---------------------------------------------------------------------------

GATE = "gate"
#: Kael's walk from B5: C6, D7, E8, then through the gate to F8 and G8.
WALK = ("B5", "C6", "D7", "E8", "F8", "G8")
#: The goblin's trigger as code names it: its token, the step, the square.
TRIGGER = ready_trigger_id(fixture.GOBLIN, 3, (4, 7))
SET_UP = ["start_encounter", "begin", "ready", "end", "begin"]


def _creature_state(template: str, hp: int) -> CreatureState:
    return CreatureState(
        template_record_key=template,
        hit_points=HitPoints(current=hp, maximum=hp, temporary=0),
        conditions=(),
        active_effects=(),
        death_state=DeathState(successes=0, failures=0, stable=False, dead=False),
        zero_hit_point_treatment=ZeroHitPointTreatment(subject="monster"),
    )


def _yard(goblin_id: UUID, hero_id: UUID) -> Any:
    """The mill yard with the gate open between E8 and F8 and the goblin at
    F9 beside it (``test_creature_door_turn``)."""
    built = fixture.build(
        fixture.FixtureRefs(
            hero_ref=f"character:{hero_id}", goblin_ref=f"creature:{goblin_id}"
        ),
        with_hidden=False,
    )
    gate = Feature(
        feature_id=GATE,
        kind="door",
        label=GATE,
        edge=Edge(orient="v", col=5, row=7),
        state="open",
        fits="medium",
        blocks_sight="full",
    )
    return built.model_copy(
        update={
            "features": (*built.features, gate),
            "tokens": tuple(
                (
                    t.model_copy(update={"square": (5, 8)})
                    if t.token_id == fixture.GOBLIN
                    else t
                )
                for t in built.tokens
            ),
        }
    )


@pytest.fixture()
def door(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Callable[[], _World]]:
    """Kael's turn begun in a fight with a stored goblin that readied the
    gate for E8; the story's sequence service is the real one."""
    worlds: list[_World] = []

    def open_() -> _World:
        goblin_id = uuid4()
        made = spatial._make_rig  # noqa: SLF001

        def make(factory: Any, **kw: Any) -> Any:
            hero_id = spatial.srd_character().sheet_id
            return made(
                factory,
                _yard(goblin_id, hero_id),
                coordination_reader=_reader(factory),
                subject_loader=kw["adjudication"]._subject,  # noqa: SLF001
                **kw,
            )

        monkeypatch.setattr(spatial, "_make_rig", make)
        world = reroll._world(session_factory, monkeypatch, species=None)
        monkeypatch.setattr(spatial, "_make_rig", made)
        index = world.adjudication.index
        goblin = SubjectReference(kind="creature", subject_id=goblin_id)
        with session_factory() as s:
            state_store.create_creature(
                s,
                world.rig.story_id,
                "Goblin",
                _creature_state(GOBLIN_TEMPLATE, 10),
                index.binding,
                now="t",
                creature_id=goblin_id,
            )
            read = coordination.read(s, world.rig.story_id)
            doc, start = coordination.start_encounter(
                read.document,
                (
                    InitiativeEntry(subject=goblin, total=15),
                    InitiativeEntry(subject=world.me, total=9),
                ),
                encounter_id=uuid4(),
            )
            doc, begin = coordination.apply_edge(
                doc, "begin", goblin, begun_this_turn=False
            )
            doc, ready = coordination.ready(
                doc,
                ReadiedAction(
                    reactor=goblin,
                    trigger=ReadyTrigger(squares=("E8",)),
                    response=ReadyResponse(kind="close_door", door_id=GATE),
                ),
            )
            doc, end = coordination.apply_edge(doc, "end", goblin, begun_this_turn=True)
            doc, kael = coordination.apply_edge(
                doc, "begin", world.me, begun_this_turn=False
            )
            coordination.commit(
                s,
                read,
                doc,
                (start, begin, ready, end, kael),
                turn_id=uuid4(),
                now="t",
            )
            s.commit()
        world.goblin = goblin  # type: ignore[attr-defined]
        worlds.append(world)
        return world

    yield open_
    for w in worlds:
        w.rig.orch.close()


def _answer(goblin: SubjectReference, shut: bool) -> dict[str, Any]:
    """The GameMaster's answer to the trigger the move showed it."""
    me = {"kind": "creature", "subject_id": str(goblin.subject_id)}
    if shut:
        return {
            "check_label": "The goblin slams the gate",
            "subsystem_tag": "interaction",
            "visibility": "shown",
            "operation": "close_door",
            "subject": me,
            "reaction_to": TRIGGER,
        }
    return {
        "check_label": "The goblin holds back",
        "subsystem_tag": "reaction",
        "visibility": "shown",
        "operation": "decline_reaction",
        "subject": me,
        "reaction_to": TRIGGER,
    }


def _walk(world: _World, shut: bool = True) -> Any:
    world.adjudication.rolls = [_answer(world.goblin, shut)]  # type: ignore[attr-defined]
    return world.rig.turn("I head through the gate.", DrawnRoute(squares=WALK))


def _document(world: _World) -> Any:
    with world.rig.session_factory() as s:
        return coordination.read(s, world.rig.story_id).document


def _at(world: _World) -> str:
    return _at_rig(world.rig, fixture.HERO)


def _gate(world: _World) -> str:
    snap = world.rig.revisions()[-1].snapshot
    [feature] = [f for f in snap.features if f.feature_id == GATE]
    return feature.state


def _reactions(world: _World) -> int:
    return _kinds(world.rig).count("reaction")


def _spent_once(world: _World) -> None:
    """The goblin's one Reaction is logged once and its Ready is gone."""
    goblin = world.goblin  # type: ignore[attr-defined]
    assert _reactions(world) == 1, _kinds(world.rig)
    document = _document(world)
    assert coordination.reaction_spent(document, goblin)
    assert coordination.readied(document, goblin) is None


def _shut_and_asked(world: _World) -> Any:
    """The announce Turn: the gate shut as Kael entered E8, delivered with
    its Reaction; he is asked whether to keep going."""
    _delivered(_walk(world))
    assert world.drawn == []
    assert _at(world) == "E8" and _gate(world) == "closed"
    _spent_once(world)
    view = world.sequences.current(world.rig.story_id)
    assert view is not None and view.pending_decision is not None
    assert [o.option_id for o in view.pending_decision.options] == [
        "keep_going",
        "stop",
    ]
    return view.pending_decision


@pytest.mark.parametrize(
    ("option", "square", "gate"),
    [("keep_going", "G8", "open"), ("stop", "E8", "closed")],
)
def test_the_shut_gate_is_delivered_once_and_the_resume_reads_it(
    door: Any, faces: list[int], option: str, square: str, gate: str  # noqa: F811
) -> None:
    world = door()
    _shut_and_asked(world)
    ready = world.answer(option)
    assert ready.interaction_phase is RpgInteractionPhase.READY_FOR_NARRATION
    _delivered(world.resume(ready.sequence_id))
    assert world.drawn == []
    assert _at(world) == square and _gate(world) == gate
    _spent_once(world)
    # A replayed resume is refused and changes nothing.
    revisions = world.rig.revisions()
    again = world.resume(ready.sequence_id)
    assert again.disposition is PipelineDisposition.PIPELINE_ERROR
    assert world.rig.revisions() == revisions
    _spent_once(world)


def test_a_failed_announce_turn_takes_no_reaction_and_its_retry_takes_one(
    door: Any, faces: list[int]  # noqa: F811
) -> None:
    """The announce Turn commits the shut gate, the Reaction, the sequence
    and its checkpoint together. A Writer failure there rolls all of them
    back; the retried move then takes the Reaction once."""
    world = door()
    revisions = world.rig.revisions()
    writer = world.rig.orch._writer_service  # noqa: SLF001
    writer.raise_exc = RuntimeError("writer down")
    failed = _walk(world)
    assert failed.disposition is PipelineDisposition.PIPELINE_ERROR
    assert world.rig.revisions() == revisions
    assert _at(world) == "B5" and _gate(world) == "open"
    assert _kinds(world.rig) == SET_UP
    document = _document(world)
    goblin = world.goblin  # type: ignore[attr-defined]
    assert not coordination.reaction_spent(document, goblin)
    assert coordination.readied(document, goblin) is not None
    assert world.sequences.current(world.rig.story_id) is None
    writer.raise_exc = None
    _shut_and_asked(world)


def test_a_failed_narration_rolls_back_and_the_retry_spends_nothing_again(
    door: Any, faces: list[int]  # noqa: F811
) -> None:
    world = door()
    stale = _shut_and_asked(world)
    ready = world.answer("keep_going")
    # The same answer again (a retried request) is refused.
    with pytest.raises(ActionResolutionError):
        world.sequences.submit_decision(
            MechanicalDecisionSubmission(
                decision_request_id=stale.decision_request_id,
                expected_decision_revision=stale.decision_revision,
                option_id="keep_going",
            )
        )
    before = (world.rig.revisions(), _kinds(world.rig), _document(world))
    writer = world.rig.orch._writer_service  # noqa: SLF001
    writer.raise_exc = RuntimeError("writer down")
    failed = world.resume(ready.sequence_id)
    assert failed.disposition is PipelineDisposition.PIPELINE_ERROR
    # Rolled back to the announce Turn's state: Kael at E8 behind the shut
    # gate, the Reaction taken once.
    assert (world.rig.revisions(), _kinds(world.rig), _document(world)) == before
    _spent_once(world)
    writer.raise_exc = None
    _delivered(world.resume(ready.sequence_id))
    assert _at(world) == "G8" and _gate(world) == "open"
    _spent_once(world)
    assert world.drawn == []


def test_a_resume_that_lost_the_checkpoint_refuses_rather_than_spend_again(
    door: Any,
    faces: list[int],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Controlled negative: with the 15b-50 offset dropped, the resume's
    ledger re-checks the delivered door against the Reaction it already took
    and refuses; nothing is spent twice. So the resumes above deliver only
    because the checkpoint covers the door."""
    from afterworlds.pipeline.rpg import service

    world = door()
    _shut_and_asked(world)
    ready = world.answer("keep_going")
    ledger = service._ledger  # noqa: SLF001

    def forgetting(*a: Any, **kw: Any) -> Any:
        if len(a) > 5:  # *delivered* passed sixth
            a = (*a[:5], 0, *a[6:])
        else:
            kw["delivered"] = 0
        return ledger(*a, **kw)

    monkeypatch.setattr(service, "_ledger", forgetting)
    revisions = world.rig.revisions()
    with caplog.at_level(logging.WARNING, logger=disclosure.__name__):
        lost = world.resume(ready.sequence_id)
    assert lost.disposition is PipelineDisposition.PIPELINE_ERROR
    # The party reads the generic text; the precise cause names the goblin.
    summary = lost.pipeline_error_summary or ""
    assert disclosure.GENERIC in summary
    assert str(world.goblin.subject_id) not in summary  # type: ignore[attr-defined]
    assert "already took its Reaction" in caplog.text
    assert world.rig.revisions() == revisions
    assert _at(world) == "E8"
    _spent_once(world)


def test_a_declined_door_asks_nothing_and_the_ready_holds(
    door: Any, faces: list[int]  # noqa: F811
) -> None:
    """Negative control: the same move with the door declined."""
    world = door()
    _delivered(_walk(world, shut=False))
    assert world.sequences.current(world.rig.story_id) is None
    assert _at(world) == "G8" and _gate(world) == "open"
    assert _kinds(world.rig) == [*SET_UP, "move"]
    document = _document(world)
    goblin = world.goblin  # type: ignore[attr-defined]
    assert not coordination.reaction_spent(document, goblin)
    assert coordination.readied(document, goblin) is not None


# ---------------------------------------------------------------------------
# A non-acting Orc threatened only by the sum of a Multiattack
# ---------------------------------------------------------------------------

#: The Brown Bear's Bite (1d8 + 3) and Claw (1d4 + 3) (``animals.md``:784,
#: :786): at most 19 and 11 on a Critical Hit, so 30 together
#: (``test_m1_playability._bear_on``).
BEAR = "animals.brown_bear"


def _bear(world: _World) -> SubjectReference:
    with world.rig.session_factory() as s:
        bear = state_store.create_creature(
            s,
            world.rig.story_id,
            "Brown Bear",
            _creature_state(BEAR, 34),
            world.adjudication.index.binding,
            now="t",
        ).creature_id
        s.commit()
    return SubjectReference(kind="creature", subject_id=bear)


def _bear_mauls(world: _World, *entries: str) -> Any:
    """The bear's turn: it begins, *entries* land on Grisha as its
    Multiattack, it ends."""
    bear = _bear(world)
    her = {"kind": "character", "subject_id": str(world.orc_id)}  # type: ignore[attr-defined]
    attacks = [
        {
            "check_label": f"The bear's {entry}",
            "subsystem_tag": "attack",
            "visibility": "shown",
            "operation": "creature_attack",
            "creature_attack": {
                "attacker": reroll._ref(bear),  # noqa: SLF001
                "entry": entry,
                "target": her,
                "range": "within_reach",
                "cover": "none",
                "attacker_light": "bright",
                "target_light": "bright",
                "allies_within_5_feet_of_target": [],
                "multiattack": len(entries) > 1,
            },
        }
        for entry in entries
    ]
    world.adjudication.rolls = [
        reroll._edge("begin_turn", bear),  # noqa: SLF001
        *attacks,
        reroll._edge("end_turn", bear),  # noqa: SLF001
    ]
    return world.rig.turn("The bear rears over Grisha.")


@pytest.mark.parametrize("current", [25, 30], ids=["below-the-sum", "exactly-the-sum"])
def test_a_multiattack_that_only_together_could_drop_her_refuses_before_any_die(
    grisha: Any, faces: list[int], current: int  # noqa: F811
) -> None:
    """The Bite (19) or the Claw (11) alone leaves her standing; together
    (30) they can drop her. The Claw, judged on what the Bite can leave,
    refuses, and the whole Turn applies nothing."""
    world = grisha(current)
    before, read = _stored(world), _coordination(world)
    refused = _bear_mauls(world, "Bite", "Claw")
    assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
    assert world.drawn == [] and _audit(world) == []
    after = _stored(world)
    assert (after.revision, after.state) == (before.revision, before.state)
    assert _coordination(world).revision == read.revision
    assert any(
        "relentless_endurance can answer this damage's drop" in str(e)
        for e in world.adjudication.raised
    ), world.adjudication.raised
    summary = refused.pipeline_error_summary or ""
    assert summary == ORC_PUBLIC, summary
    assert str(world.orc_id) not in summary  # type: ignore[attr-defined]


@pytest.mark.parametrize(
    ("current", "entries", "left"),
    [
        (25, ("Bite",), 25 - 6),  # each alone can't: the Bite lands
        (25, ("Claw",), 25 - 6),
        (31, ("Bite", "Claw"), 31 - 6 - 6),  # one past the sum
        (40, ("Bite", "Claw"), 40 - 6 - 6),
    ],
    ids=["bite-alone", "claw-alone", "one-past-the-sum", "well-past-the-sum"],
)
def test_attacks_whose_sum_cannot_drop_her_deliver_and_persist(
    grisha: Any,  # noqa: F811
    faces: list[int],  # noqa: F811
    current: int,
    entries: tuple[str, ...],
    left: int,
) -> None:
    """Controls: every d20 15 hits; every other die 3, so the Bite (1d8 + 3)
    and the Claw (1d4 + 3) each deal 6."""
    world = grisha(current)
    _delivered(_bear_mauls(world, *entries))
    assert world.drawn.count("1d20") == len(entries), world.drawn
    assert _stored(world).state.hit_points.current == left
    assert world.state().hit_points.current == world.state().hit_points.maximum


# ---------------------------------------------------------------------------
# An unseen charge the map contradicts
# ---------------------------------------------------------------------------

#: The hidden rhinoceros's run from G8 (around the barrels on F7): north to
#: G5, then four steps west straight at the hero on B5, each nearer, so 20
#: feet. The Gore (2d8 + 5) adds 2d8 after a 20-foot straight run
#: (``animals.md``:5530; ``straight_toward_ft``).
RUN = ("G7", "G6", "G5", "F5", "E5", "D5", "C5")


@pytest.fixture()
def hidden_rhino(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> Iterator[tuple[Any, Any, Any]]:
    """``test_creature_move_turn``'s yard with its creature a hidden
    rhinoceros and the hero's token the rig's own character
    (``test_m1_refusal_disclosure_turn``)."""
    from tests.pipeline.orchestrator import test_creature_move_turn as yard
    from tests.pipeline.orchestrator.test_m1_move_disclosure_turn import _hide_goblin
    from tests.rpg_characters import srd_character

    monkeypatch.setattr(yard, "GOBLIN_TEMPLATE", "animals.rhinoceros")
    hero_sheet = srd_character()
    monkeypatch.setattr(spatial, "srd_character", lambda: hero_sheet)
    monkeypatch.setattr(
        fixture,
        "FixtureRefs",
        partial(fixture.FixtureRefs, hero_ref=f"character:{hero_sheet.sheet_id}"),
    )
    _hide_goblin(monkeypatch)
    rig, adjudication, rhino = yard._setup(session_factory)  # noqa: SLF001
    token = rig.revisions()[-1].snapshot.token(fixture.GOBLIN)
    assert token is not None and token.hidden  # the party does not see it
    yield rig, adjudication, rhino
    rig.orch.close()


def _charge(rig: Any, rhino: Any, **stated: Any) -> list[dict[str, Any]]:
    me = {"kind": "creature", "subject_id": str(rhino.subject_id)}
    run = {
        "check_label": "Something moves",
        "subsystem_tag": "movement",
        "visibility": "shown",
        "operation": "creature_move",
        "creature_move": {
            "mover": me,
            "route": list(RUN),
            "dash": False,
            "disengage": False,
            "aware_of": [fixture.HERO],
        },
    }
    gore = {
        "check_label": "It gores",
        "subsystem_tag": "attack",
        "visibility": "shown",
        "operation": "creature_attack",
        "creature_attack": {
            "attacker": me,
            "entry": "Gore",
            "target": {"kind": "character", "subject_id": str(rig.sheet.sheet_id)},
            "range": "within_reach",
            "cover": "none",
            "attacker_light": "bright",
            "target_light": "bright",
            "target_within_5_feet": True,
            **stated,
        },
    }
    return [run, gore]


def test_an_unseen_charge_the_map_contradicts_tells_the_party_nothing_of_it(
    hidden_rhino: Any,
    faces: list[int],  # noqa: F811
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The GameMaster runs the hidden rhinoceros 20 feet straight at the
    hero in this Turn, then states its Gore followed no charge. The Turn is
    refused before any die: the run is not staged and nothing is logged.
    The party reads that the statement differs from the map, and nothing of
    the distance, the squares, the creature's id or its template; the
    distance stays on the logged cause."""
    rig, adjudication, rhino = hidden_rhino
    adjudication.rolls = _charge(rig, rhino, moved_straight_toward_target=False)
    before = rig.revisions()
    with caplog.at_level(logging.WARNING, logger=disclosure.__name__):
        result = rig.turn("I brace for whatever is out there.")
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    assert _World.drawn == [] and rig.revisions() == before  # type: ignore[attr-defined]
    assert _kinds(rig) == ["start_encounter", "begin"]
    assert rig.seen.writes == 0  # nothing was narrated
    summary = result.pipeline_error_summary or ""
    assert summary == (
        "adjudication pass failed: [invalid_selection] 'It gores': "
        "moved_straight_toward_target differs from the route the map records; "
        "leave it out and the map decides"
    ), summary
    for hidden in (str(rhino.subject_id), "rhinoceros", "feet", "G8", *RUN):
        assert hidden not in summary, hidden
    assert "on the map the attacker moved 20 feet" in caplog.text


@pytest.mark.parametrize("stated", [{}, {"moved_straight_toward_target": True}])
def test_the_same_charge_left_to_the_map_or_stated_rightly_is_delivered(
    hidden_rhino: Any, faces: list[int], stated: dict[str, Any]  # noqa: F811
) -> None:
    """Controls: the run is staged and the Gore lands with its charge
    (every d20 15, every other die 3)."""
    rig, adjudication, rhino = hidden_rhino
    adjudication.rolls = _charge(rig, rhino, **stated)
    result = rig.turn("I brace for whatever is out there.")
    assert (
        result.disposition is PipelineDisposition.DELIVERED
    ), result.pipeline_error_summary
    assert _at_rig(rig, fixture.GOBLIN) == "C5"
    # The run, the attack's action and the route the attack ended.
    assert _kinds(rig) == ["start_encounter", "begin", "move", "use", "attacked"]
    # The Gore's 2d8, then the charge's extra 2d8: the map's 20 feet count.
    assert _World.drawn == ["1d20", "2d8", "2d8"]  # type: ignore[attr-defined]


def _at_rig(rig: Any, token_id: str) -> str:
    token = rig.revisions()[-1].snapshot.token(token_id)
    assert token is not None and token.square is not None
    return coords.label(token.square)
