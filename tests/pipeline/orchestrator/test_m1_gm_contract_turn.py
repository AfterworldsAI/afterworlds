"""#231 M1 (CRD Issue 15d): the GameMaster's scene on a delivered Turn,
prompt v50.

A Sphinx of Wonder stored in the story and named by no proposal appears in
the GameMaster's mechanical scene marked ``check_save_reaction``, as the
production scene loader lists every story creature. The GameMaster-only
scene never reaches the Writer, and the check stated with an empty list is
delivered with its one d20.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any
from unittest.mock import MagicMock

import pytest

from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import burst, scene
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
from tests.pipeline.orchestrator.test_burst_of_ingenuity_turn import (
    CLIMB,
    _d20s,
    _rig,
    _Story,
)
from tests.pipeline.orchestrator.test_m1_contributor_turns import _read
from tests.pipeline.orchestrator.test_rage_turn import _FakeProvider


class _Recording(_FakeProvider):
    def __init__(self, proposals: list[Any], seen: list[Any]) -> None:
        super().__init__(proposals)
        self._seen = seen

    def call(self, request: Any) -> Any:
        self._seen.append(request)
        return super().call(request)


class _Scened(_Story):
    """The real pass with ``scene.render`` over the sphinx stored in the
    story DB, and every provider request recorded."""

    requests: list[Any]

    def adjudicate(self, ctx: Any, state: Any, sheet: Any, dice: Any, **kw: Any) -> Any:
        self.sheet = sheet
        self.dice = MagicMock(wraps=dice)

        def render(story: Any, actor: Any) -> str:
            # As production's loader calls it, over the story's stored
            # creatures; the loader itself needs a stored rules package this
            # rig lacks ("absent: no package").
            stored = self._templates(story, burst.TEMPLATES)
            return scene.render(actor, stored, _read(self._factory, story).document)

        service = RpgAdjudicationPassService(
            adapter=D20RulesSystemAdapter(),
            subject_loader=self._subject,
            coordination_loader=lambda story: _read(self._factory, story),
            bounded_loader=lambda _story, _ref: [],
            aura_loader=lambda _story: [],
            template_loader=self._templates,
            scene_loader=render,
        )
        kw["provider"] = _Recording(self.rolls, self.requests)
        return service.adjudicate(ctx, state, self._held(sheet), self.dice, **kw)


def _strings(node: Any) -> Iterator[str]:
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for value in node.values():
            yield from _strings(value)
    elif isinstance(node, list | tuple):
        for value in node:
            yield from _strings(value)


@pytest.mark.parametrize("spent", [2, 0], ids=["named_spent", "stated_empty"])
def test_the_gamemaster_alone_sees_the_marked_sphinx(
    spent: int, session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Named while spent (the contract names it by range alone), the sphinx's
    id is in the proposal itself, so this is the case that could leak; an
    able one is out of range ([])."""
    rig, adjudication, sphinx = _rig(session_factory, monkeypatch, spent=spent)
    adjudication.__class__ = _Scened
    adjudication.requests = []
    named = [{"kind": "creature", "subject_id": str(sphinx.subject_id)}]
    try:
        adjudication.rolls = [{**CLIMB, "auras_in_range": named if spent else []}]
        delivered = rig.turn("I climb the crumbling wall.")
        assert (
            delivered.disposition is PipelineDisposition.DELIVERED
        ), delivered.pipeline_error_summary
        assert _d20s(adjudication) == ["1d20"]

        [request] = adjudication.requests
        gm = "\n".join(_strings(request.model_dump(mode="json")))
        assert '"check_save_reaction": "Burst of Ingenuity"' in gm
        assert str(sphinx.subject_id) in gm

        writer = "\n".join(content for _, content in rig.seen.writer)
        assert writer, "the Writer saw the Turn"
        result = delivered.rpg_adjudication_result
        assert result is not None
        shown = "\n".join(
            _strings([v.model_dump(mode="json") for v in result.writer_views])
        )
        for surface in (writer, shown):
            for hidden in (str(sphinx.subject_id), "check_save_reaction", "Ingenuity"):
                assert hidden not in surface, hidden
    finally:
        rig.orch.close()
