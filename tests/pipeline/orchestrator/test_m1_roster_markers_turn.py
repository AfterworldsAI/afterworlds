"""#231 M1 (CRD Issue 15d): prompt v53's roster markers on delivered Turns.

A Hobgoblin Captain stored in the story is the target of the Fighter's
Club. The GameMaster's mechanical scene marks it ``aura_of_authority`` with
its ``aura_feet``; the Writer and the player's views never see the marker.
Whether the Fighter is the Captain's ally is the GameMaster's statement:

* ``[]`` (not its ally): the attack is delivered with its d20;
* named (its ally): refused before any die, naming neither creature nor
  trait;
* unstated: refused before any die with exactly one GameMaster call. The
  engine never asks again, as the prompt now says.

The same single-call failure holds for the Dark One's Blessing fields the
prompt no longer says the engine asks for (``target_is_enemy``,
``enemies_within_10_feet``).
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any
from unittest.mock import MagicMock

import pytest

from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import scene
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
from afterworlds.services.dnd5e_state import store as state_store
from tests.pipeline.orchestrator import test_reroll_turn as reroll
from tests.pipeline.orchestrator.test_fiend_turn import (  # noqa: F401 (fixtures)
    _attack,
    _club,
    beside,
    opened,
)
from tests.pipeline.orchestrator.test_m1_contributor_turns import (
    _club_attack,
    _me,
    _Pass,
    _read,
    _story,
)
from tests.pipeline.orchestrator.test_rage_turn import _edge, _FakeProvider
from tests.pipeline.orchestrator.test_reroll_turn import faces  # noqa: F401
from tests.pipeline.rpg.test_weapon_attacks import _creature

CAPTAIN = "monsters.hobgoblins.hobgoblin_captain"


class _Recording(_FakeProvider):
    def __init__(self, proposals: list[Any], seen: list[Any]) -> None:
        super().__init__(proposals)
        self._seen = seen

    def call(self, request: Any) -> Any:
        self._seen.append(request)
        return super().call(request)


class _Scened(_Pass):
    """The real pass, with ``scene.render`` over the story's stored Captain
    (production's loader lists every story creature) and every GameMaster
    request recorded."""

    requests: list[Any]

    def adjudicate(self, ctx: Any, state: Any, sheet: Any, dice: Any, **kw: Any) -> Any:
        self.sheet = sheet
        self.dice = MagicMock(wraps=dice)

        def render(story: Any, actor: Any) -> str:
            return scene.render(
                actor, [self.goblin], _read(self._factory, story).document
            )

        service = RpgAdjudicationPassService(
            adapter=D20RulesSystemAdapter(),
            subject_loader=self._subject,
            coordination_loader=lambda story: _read(self._factory, story),
            bounded_loader=lambda _story, _ref: [],
            aura_loader=lambda _story: [],
            scene_loader=render,
        )
        kw["provider"] = _Recording(self.rolls, self.requests)
        try:
            return service.adjudicate(ctx, state, self._held(sheet), self.dice, **kw)
        except Exception as exc:
            self.raised.append(exc)  # type: ignore[arg-type]
            raise


@pytest.fixture()
def captain(session_factory: Any, monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    held = _creature(CAPTAIN, hp=58)
    rig, adjudication, _ = _story(
        session_factory, monkeypatch, {"cls": "classes.fighter", "level": 1}, held
    )
    adjudication.__class__ = _Scened
    adjudication.requests = []
    with monkeypatch.context() as m, session_factory() as s:
        m.setattr(state_store, "uuid4", lambda: held.subject_id)
        state_store.create_creature(
            s,
            rig.story_id,
            "Captain Vrask",
            held.stored.state,
            rig.sheet.stored.binding,
            now="t",
        )
        s.commit()
    try:
        yield rig, adjudication, held
    finally:
        rig.orch.close()


def _strings(node: Any) -> Iterator[str]:
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for value in node.values():
            yield from _strings(value)
    elif isinstance(node, list | tuple):
        for value in node:
            yield from _strings(value)


def _swing(rig: Any, held: Any, auras: Any) -> list[dict[str, Any]]:
    club = _club_attack(held)
    if auras is not None:
        club["weapon_attack"]["auras_in_range"] = auras
    return [_edge("begin_turn", _me(rig)), club]


def _quiet(summary: str | None, held: Any) -> None:
    text = (summary or "").lower()
    for word in ("hobgoblin", "captain", "authority", "aura_feet", "vrask"):
        assert word not in text, text
    assert str(held.subject_id) not in text


def test_the_marked_captain_stated_empty_is_delivered_and_stays_backend(
    captain: Any,
) -> None:
    rig, adjudication, held = captain
    adjudication.rolls = _swing(rig, held, [])
    delivered = rig.turn("I swing my club at the hobgoblin.")
    assert (
        delivered.disposition is PipelineDisposition.DELIVERED
    ), delivered.pipeline_error_summary
    assert adjudication.dice.roll.call_args_list[0].args[0] == "1d20"

    [request] = adjudication.requests
    gm = "\n".join(_strings(request.model_dump(mode="json")))
    assert '"aura_of_authority": "Aura of Authority"' in gm
    assert '"aura_feet": 10' in gm

    writer = "\n".join(content for _, content in rig.seen.writer)
    assert writer, "the Writer saw the Turn"
    result = delivered.rpg_adjudication_result
    assert result is not None
    shown = "\n".join(
        _strings([v.model_dump(mode="json") for v in result.writer_views])
    )
    for surface in (writer, shown):
        for hidden in ("aura_of_authority", "aura_feet", "Aura of Authority"):
            assert hidden not in surface, hidden


@pytest.mark.parametrize("stated", ["named", "unstated"])
def test_a_captain_named_or_unstated_fails_once_before_any_die(
    captain: Any, stated: str
) -> None:
    rig, adjudication, held = captain
    named = [{"kind": "creature", "subject_id": str(held.subject_id)}]
    adjudication.rolls = _swing(rig, held, named if stated == "named" else None)
    refused = rig.turn("I swing my club at the hobgoblin.")
    assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
    assert adjudication.dice.roll.call_args_list == []
    assert len(adjudication.requests) == 1  # no second ask
    _quiet(refused.pipeline_error_summary, held)


def test_without_the_roster_check_the_unstated_swing_rolls(
    captain: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Controlled negative: the refusal is the roster check's, which the
    marker exists to feed."""
    from afterworlds.pipeline.rpg import prose_holds

    monkeypatch.setattr(prose_holds, "check_covering", lambda *_a: set())
    rig, adjudication, held = captain
    adjudication.rolls = _swing(rig, held, None)
    delivered = rig.turn("I swing my club at the hobgoblin.")
    assert (
        delivered.disposition is PipelineDisposition.DELIVERED
    ), delivered.pipeline_error_summary


# -- The drop fields: needed, never asked ------------------------------------


class _Counting(reroll._FakeProvider):  # type: ignore[name-defined]
    calls = 0

    def call(self, request: Any) -> Any:
        type(self).calls += 1
        return super().call(request)


@pytest.mark.parametrize("field", ["target_is_enemy", "enemies_within_10_feet"])
def test_a_needed_drop_field_left_null_fails_with_one_call(
    request: pytest.FixtureRequest,
    monkeypatch: pytest.MonkeyPatch,
    faces: list[int],  # noqa: F811
    field: str,
) -> None:
    monkeypatch.setattr(reroll, "_FakeProvider", _Counting)
    _Counting.calls = 0
    if field == "target_is_enemy":
        world = request.getfixturevalue("opened")()
        world.adjudication.rolls = _attack(world)
    else:
        world = request.getfixturevalue("beside")
        world.adjudication.rolls = [reroll._edge("begin_turn", world.me), _club(world)]
    refused = world.rig.turn("I swing my club at the wolf.")
    assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
    assert world.drawn == [] and world.wolf_hp() == 1
    assert any(field in str(e) for e in world.adjudication.raised)
    assert _Counting.calls == 1
