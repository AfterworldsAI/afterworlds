"""CRD Issue 15d (#231): a creature's rest on delivered Turns.

The GameMaster names the resting creature in each rest step's ``subject``.
The real adjudication pass reads the Vrock from the store each Turn, as the
service's subject reader does, and the orchestrator writes the rest's
effects to the Vrock's own row; the character's sheet is untouched.
"""

from __future__ import annotations

import dataclasses
import json
import logging
from typing import Any
from uuid import UUID

import pytest
import sqlalchemy as sa

from afterworlds.models.dnd5e_state import SubjectReference
from afterworlds.models.rpg import SubjectRef
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import disclosure
from afterworlds.services.dnd5e_state import store as state_store
from afterworlds.services.dnd5e_state.turn import TurnCreature
from tests.pipeline.orchestrator.test_creature_move_turn import _Pass
from tests.pipeline.orchestrator.test_rage_turn import (
    _SLEPT,
    HOUR,
    _edge,
    _rest,
    _Spanning,
    _start_encounter,
)
from tests.pipeline.orchestrator.test_spatial_turn import _make_rig
from tests.pipeline.rpg.test_rest_creature import VROCK, _counter, _vrock


class _Stored(_Pass):
    """The pass, reading the Vrock from the store on every Turn."""

    def _subject(self, _story: UUID, ref: SubjectRef) -> Any:
        if ref.kind != "creature":
            return self.sheet
        with self._factory() as s:
            stored = state_store.get_creature(s, ref.subject_id)
        assert stored is not None
        return dataclasses.replace(self.goblin, stored=stored)


def _who(vrock: TurnCreature) -> dict[str, Any]:
    return {"subject": {"kind": "creature", "subject_id": str(vrock.subject_id)}}


def test_a_vrocks_rests_on_delivered_turns_give_back_its_uses(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    vrock = _vrock("Spores", "Stunning Screech")
    adjudication = _Stored(session_factory, vrock)
    rig = _make_rig(session_factory, adjudication=adjudication)
    try:
        with monkeypatch.context() as m, session_factory() as s:
            m.setattr(state_store, "uuid4", lambda: vrock.subject_id)
            state_store.create_creature(
                s,
                rig.story_id,
                "Skreel",
                vrock.stored.state,
                rig.sheet.stored.binding,
                now="t",
            )
            s.commit()

        def stored() -> Any:
            with session_factory() as s:
                found = state_store.get_creature(s, vrock.subject_id)
                sheet = state_store.get_character(s, rig.sheet.sheet_id)
            assert found is not None and sheet is not None
            return found.state, sheet.revision

        def turn(*proposals: dict[str, Any]) -> Any:
            adjudication.rolls = list(proposals)
            result = rig.turn("Skreel settles on the ridge.")
            assert (
                result.disposition is PipelineDisposition.DELIVERED
            ), result.pipeline_error_summary
            return result.rpg_adjudication_result

        def spent(state: Any) -> dict[str, int]:
            return {
                c.counter_id.rsplit("/", 1)[-1]: c.expended
                for c in state.usage_counters
            }

        _, sheet_revision = stored()
        # A Short Rest over two Turns: the Recharge entry back, not the 1/Day.
        turn(_rest("start", rest="short", **_who(vrock)))
        state, _ = stored()
        assert state.rest_anchors.episode.segment == "rest-1.1"
        short = _rest(
            "finish",
            "rest-1.1",
            HOUR,
            hit_point_dice="decline",
            rest_activity={"beyond_light_activity": False},
            **_who(vrock),
        )
        turn(short)
        state, _ = stored()
        assert spent(state) == {"Spores": 0, "Stunning Screech": 1}
        assert state.rest_anchors.last_short_rest_marker == "rest-1"
        # The same finish again: no rest in progress, nothing given twice.
        adjudication.rolls = [short]
        rig_result = rig.turn("Again.")
        assert rig_result.disposition is PipelineDisposition.PIPELINE_ERROR
        assert "no rest in progress" in str(rig_result.pipeline_error_summary)

        # A Long Rest in one Turn: the daily use back and Hit Points whole.
        result = turn(
            _rest("start", rest="long", **_who(vrock)),
            _rest("finish", "rest-2.1", 8 * HOUR, rest_activity=_SLEPT, **_who(vrock)),
        )
        state, revision = stored()
        assert spent(state) == {"Spores": 0, "Stunning Screech": 0}
        assert state.hit_points.current == state.hit_points.maximum == 104
        assert state.rest_anchors.last_long_rest_marker == "rest-2"
        assert revision == sheet_revision  # the character's sheet is untouched
        finished = json.loads(result.proposals[-1].modifiers_json)
        assert finished["subject"]["subject_id"] == str(vrock.subject_id)
        assert finished["uses"] == [
            {
                "counter": _counter(VROCK, "Stunning Screech").counter_id,
                "expended_before": 1,
                "expended_after": 0,
            }
        ]
    finally:
        rig.orch.close()


# ---------------------------------------------------------------------------
# What a creature's rest shows, and to whom
# ---------------------------------------------------------------------------


class _FromStore(dict[str, Any]):
    """Creatures by id, each read from the store whenever the pass asks."""

    def __init__(self, factory: Any, template: TurnCreature) -> None:
        super().__init__()
        self._factory, self._template = factory, template

    def get(self, key: str, default: Any = None) -> Any:
        with self._factory() as s:
            stored = state_store.get_creature(s, UUID(key))
        if stored is None:
            return default
        return dataclasses.replace(self._template, stored=stored)


def _story(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, *creatures: TurnCreature
) -> _Spanning:
    """A Barbarian 3's story, its sheet reloaded each Turn, with *creatures*
    of the story in the store (Skreel, then Gnash)."""
    story = _Spanning(session_factory, monkeypatch)
    story.adjudication.creatures = _FromStore(session_factory, creatures[0])
    for creature, name in zip(creatures, ("Skreel", "Gnash"), strict=False):
        with monkeypatch.context() as m, session_factory() as s:
            m.setattr(state_store, "uuid4", lambda c=creature: c.subject_id)
            state_store.create_creature(
                s,
                story.rig.story_id,
                name,
                creature.stored.state,
                story.rig.sheet.stored.binding,
                now="t",
            )
            s.commit()
    return story


def _creature_state(story: _Spanning, creature: TurnCreature) -> Any:
    with story.factory() as s:
        found = state_store.get_creature(s, creature.subject_id)
    assert found is not None
    return found.state


def _ref(creature: TurnCreature) -> SubjectReference:
    return SubjectReference(kind="creature", subject_id=creature.subject_id)


def _hidden(*args: Any, **kw: Any) -> dict[str, Any]:
    return _rest(*args, **kw) | {"visibility": "hidden"}


def _beyond_the_gamemaster(story: _Spanning, *proposals: dict[str, Any]) -> str:
    """One delivered Turn of *proposals*: all that reached anyone but the
    GameMaster (the Planner's and the Writer's ledgers, and the Turn's own
    response), as one lowercase text."""
    story.adjudication.rolls = list(proposals)
    result = story.rig.turn("Skreel settles on the ridge.")
    assert (
        result.disposition is PipelineDisposition.DELIVERED
    ), result.pipeline_error_summary
    seen = story.rig.seen
    return json.dumps(
        [
            seen.planner,
            seen.writer,
            result.delivered_output,
            result.pipeline_error_summary,
            result.pending_roll_redirect_message,
        ]
    ).lower()


#: What the audit alone may hold of a creature's rest.
_REST_INTERNALS = (
    "rest-1",
    "rest_anchors",
    "rest_instance",
    "usage_counter",
    "expended",
    "hit_point",
    "authorities",
    "physical_exertion",
    "spores",
    "screech",
    VROCK,
)


def test_a_hidden_creature_rest_reaches_no_one_but_the_gamemaster(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Skreel's hidden Long Rest, interrupted by its exertion after an hour
    (a Short Rest's benefits: Spores back), resumed and finished (the
    Screech and its Hit Points back). Neither the Planner nor the Writer nor
    the Turn's response learns of it: not the creature, its name, the rest,
    its interruption, Hit Points or uses; the character's sheet is
    untouched. Each step is audited hidden."""
    vrock = _vrock("Spores", "Stunning Screech")
    story = _story(session_factory, monkeypatch, vrock)
    who = _who(vrock)
    secrets = (
        str(vrock.subject_id),
        "skreel",
        "vrock",
        "short rest",
        "long rest",
        "interrupt",
        *_REST_INTERNALS,
    )
    try:
        sheet = story.stored()
        exertion = {
            "rest_interruption": "physical_exertion",
            "rest_activity": {"exertion_seconds": HOUR},
        }
        for step in (
            _hidden("start", rest="long", **who),
            _hidden(
                "interrupt",
                "rest-1.1",
                HOUR,
                hit_point_dice="decline",
                **exertion,
                **who,
            ),
            _hidden("resume", "rest-1.1", **who),
            _hidden("finish", "rest-1.2", 8 * HOUR, rest_activity=_SLEPT, **who),
        ):
            seen = _beyond_the_gamemaster(story, step)
            for secret in secrets:
                assert secret not in seen, (step["rest_step"], secret)
            [views] = [c for n, c in story.rig.seen.writer if n == "rpg_adjudication"]
            assert [v["player_facing_summary"] for v in json.loads(views)["views"]] == [
                "The scene continues."
            ]
        state = _creature_state(story, vrock)
        assert {c.counter_id: c.expended for c in state.usage_counters} == {
            _counter(VROCK, "Spores").counter_id: 0,
            _counter(VROCK, "Stunning Screech").counter_id: 0,
        }
        assert state.hit_points.current == 104
        assert state.rest_anchors.last_long_rest_marker == "rest-1"
        assert story.stored() == sheet
        with story.factory() as s:
            audited = s.execute(
                sa.text(
                    "SELECT visibility, modifiers_json FROM rpg_roll_audit"
                    " WHERE story_id = :s ORDER BY global_sequence"
                ),
                {"s": str(story.rig.story_id)},
            ).all()
        rests = [
            (r.visibility, json.loads(r.modifiers_json)["step"])
            for r in audited
            if json.loads(r.modifiers_json).get("operation") == "rest"
        ]
        assert rests == [
            ("hidden", "start"),
            ("hidden", "interrupt"),
            ("hidden", "resume"),
            ("hidden", "finish"),
        ]
    finally:
        story.rig.orch.close()


def test_a_shown_creature_rest_gives_the_writer_its_label_alone(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Shown, each step reaches the Writer as the code's label of the step,
    a creature's and not the character's: never which creature, the
    segment, its Hit Points, uses or authorities."""
    vrock = _vrock("Spores")
    story = _story(session_factory, monkeypatch, vrock)
    who = _who(vrock)
    try:
        for step, label in (
            (_rest("start", rest="short", **who), "A creature's Short Rest begins"),
            (
                _rest(
                    "finish",
                    "rest-1.1",
                    HOUR,
                    hit_point_dice="decline",
                    rest_activity={"beyond_light_activity": False},
                    **who,
                ),
                "A creature's Short Rest",
            ),
        ):
            seen = _beyond_the_gamemaster(story, step)
            for secret in (str(vrock.subject_id), "skreel", *_REST_INTERNALS):
                assert secret not in seen, (step["rest_step"], secret)
            [views] = [c for n, c in story.rig.seen.writer if n == "rpg_adjudication"]
            [view] = json.loads(views)["views"]
            assert (view["check_label"], view["player_facing_summary"]) == (
                label,
                label,
            )
            assert (view["total"], view["dc"], view["outcome"]) == (None, None, None)
        assert _creature_state(story, vrock).usage_counters[0].expended == 0
    finally:
        story.rig.orch.close()


def test_rests_stay_each_subjects_own_through_combat_entry(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The character and Skreel each rest; Gnash does not. Combat between
    the character and Gnash stops the character's rest (it rolls
    Initiative), not Skreel's; Skreel joining stops Skreel's alone. Gnash,
    which never rested, records no rest at all."""
    skreel, gnash = _vrock("Spores"), _vrock()
    story = _story(session_factory, monkeypatch, skreel, gnash)
    me = story.me

    def episodes() -> tuple[Any, Any, Any]:
        return (
            story.stored().rest_anchors.episode,
            _creature_state(story, skreel).rest_anchors.episode,
            _creature_state(story, gnash).rest_anchors,
        )

    try:
        story.turn(_rest("start", rest="short"))
        story.turn(_rest("start", rest="long", **_who(skreel)))
        mine, its, never = episodes()
        # Each numbers its own rests: Skreel's start left the character's be.
        assert (mine.segment, its.segment, never) == ("rest-1.1", "rest-1.1", None)
        assert story.stored().rest_anchors.episode == mine

        story.turn(_start_encounter(me, _ref(gnash)))
        mine, its, never = episodes()
        assert (mine.stopped_by, its.stopped_by, never) == (
            "rolling_initiative",
            None,
            None,
        )

        everyone = [
            {"kind": e.subject.kind, "subject_id": str(e.subject.subject_id)}
            for e in story.encounter().order
        ]
        joining = {"kind": "creature", "subject_id": str(skreel.subject_id)}
        story.turn(
            {
                "check_label": "Initiative",
                "subsystem_tag": "combat",
                "visibility": "shown",
                "operation": "join_encounter",
                "encounter": {
                    "combatants": [joining],
                    "surprised": [],
                    "tie_order": [*everyone, joining],
                    "newcomers": [],
                },
            }
        )
        after, its, never = episodes()
        assert its.stopped_by == "rolling_initiative"
        assert after == mine and never is None
        # Skreel's uses are as they were: stopping a rest gives nothing.
        assert _creature_state(story, skreel).usage_counters[0].expended == 1
    finally:
        story.rig.orch.close()


# ---------------------------------------------------------------------------
# #231 AC6: a refused hidden Turn tells the player nothing hidden
# ---------------------------------------------------------------------------

#: A use no stat block prints: refused by name wherever a rest meets it.
SENTINEL_USE = "Sentinel Shriek"
SENTINEL_ID = UUID("5e471e1d-0000-4000-8000-00000000a6c6")


def _refused_turn(story: _Spanning, *proposals: dict[str, Any]) -> str:
    """A Turn of *proposals* that fails closed: what its response tells the
    player (the summary the turn route returns verbatim), lowercase."""
    before = (story.stored(), story.rig.revisions())
    story.adjudication.rolls = list(proposals)
    result = story.rig.turn("Skreel settles on the ridge.")
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    assert (story.stored(), story.rig.revisions()) == before  # nothing applied
    return json.dumps([result.pipeline_error_summary, result.delivered_output]).lower()


def _sentinel_vrock() -> TurnCreature:
    """A Vrock recording a spent use its stat block does not print."""
    vrock = _vrock("Spores")
    state = vrock.stored.state
    odd = _counter(VROCK, SENTINEL_USE)
    state = state.model_copy(update={"usage_counters": (*state.usage_counters, odd)})
    return dataclasses.replace(
        vrock, stored=dataclasses.replace(vrock.stored, state=state)
    )


def _short_finish(vrock: TurnCreature, **over: Any) -> dict[str, Any]:
    return (
        _rest(
            "finish",
            "rest-1.1",
            HOUR,
            hit_point_dice="decline",
            rest_activity={"beyond_light_activity": False},
            **_who(vrock),
        )
        | over
    )


def test_a_refused_hidden_creature_rest_names_nothing_hidden(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Hidden, a rest naming a creature that is not of the story, and a
    rest that meets a use its stat block does not print, are each refused,
    and the player is told neither the creature, the use, nor that a rest
    was asked: only the refusal's kind. Shown, both keep their kind and
    read generically: the stranger by uuid, the use by the vrock's
    template key (#231 M1, AC6)."""
    vrock = _sentinel_vrock()
    story = _story(session_factory, monkeypatch, vrock)
    stranger = {"subject": {"kind": "creature", "subject_id": str(SENTINEL_ID)}}
    hidden_secrets = (str(SENTINEL_ID), "sentinel", "rest", "creature", "hidden")
    try:
        told = _refused_turn(story, _hidden("start", rest="short", **stranger))
        for secret in hidden_secrets:
            assert secret not in told, secret
        assert "could not be completed" in told

        story.turn(_hidden("start", rest="short", **_who(vrock)))
        told = _refused_turn(story, _short_finish(vrock, visibility="hidden"))
        for secret in (*hidden_secrets, str(vrock.subject_id), "shriek", "spores"):
            assert secret not in told, secret
        assert told.startswith('["adjudication pass failed: [')  # its kind kept

        # Shown alone, a creature the party's view doesn't hold is never
        # named by uuid (#231 M1, AC6); the precise refusal, which does name
        # it, is logged (the control: the secret is reachable).
        caplog.clear()
        with caplog.at_level(logging.WARNING, logger=disclosure.__name__):
            shown = _refused_turn(story, _rest("start", rest="short", **stranger))
        assert str(SENTINEL_ID) not in shown and "can't be resolved here" in shown
        assert str(SENTINEL_ID) in caplog.text
        # Its use refusal names the vrock's template key, so it reads
        # generically too; the precise one names the use.
        caplog.clear()
        with caplog.at_level(logging.WARNING, logger=disclosure.__name__):
            shown = _refused_turn(story, _short_finish(vrock))
        assert "shriek" not in shown and "can't be resolved here yet" in shown
        assert SENTINEL_USE in caplog.text
    finally:
        story.rig.orch.close()


def test_a_mixed_turn_with_a_hidden_refusal_names_nothing_hidden(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A shown step of the character's own rest beside a hidden creature
    rest that is refused: the Turn fails closed and tells the player
    nothing of the hidden one, whichever comes first."""
    vrock = _sentinel_vrock()
    story = _story(session_factory, monkeypatch, vrock)
    try:
        story.turn(_hidden("start", rest="short", **_who(vrock)))
        mine = _rest("start", rest="long")
        for proposals in (
            (mine, _short_finish(vrock, visibility="hidden")),
            (_short_finish(vrock, visibility="hidden"), mine),
        ):
            told = _refused_turn(story, *proposals)
            for secret in (str(vrock.subject_id), "sentinel", "shriek", "spores"):
                assert secret not in told, secret
    finally:
        story.rig.orch.close()


def test_a_refused_hidden_creature_effect_names_nothing_hidden(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A sibling hidden adjudication: on its turn, the Vrock's hidden
    Stunning Screech, its one use already spent, is refused before any die,
    and the player learns neither the entry nor its uses. Shown, the uses
    are withheld too and logged (#231 M1, AC6)."""
    vrock = _vrock("Stunning Screech")
    story = _story(session_factory, monkeypatch, vrock)
    me, it = story.me, _ref(vrock)
    screech = {
        "check_label": "Stunning Screech",
        "subsystem_tag": "creature_effect",
        "visibility": "shown",
        "operation": "creature_save_effect",
        "creature_save_effect": {
            "source": {"kind": "creature", "subject_id": str(vrock.subject_id)},
            "entry": "Stunning Screech",
            "targets": [{"kind": "character", "subject_id": str(me.subject_id)}],
        },
    }
    try:
        story.turn(_start_encounter(me, it))
        if story.encounter().order[0].subject == me:
            story.turn(_edge("begin_turn", me), _edge("end_turn", me))
        story.turn(_edge("begin_turn", it))
        told = _refused_turn(story, screech | {"visibility": "hidden"})
        for secret in (str(vrock.subject_id), "screech", "use(s) left", "vrock"):
            assert secret not in told, secret
        # #231 M1 (AC6): shown, the creature's remaining uses are withheld
        # too; the precise count is logged.
        caplog.clear()
        with caplog.at_level(logging.WARNING, logger=disclosure.__name__):
            shown = _refused_turn(story, screech)
        assert "use(s) left" not in shown and "can't be resolved here yet" in shown
        assert "0 use(s) left" in caplog.text
    finally:
        story.rig.orch.close()
