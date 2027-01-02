"""#231 M2 (OD-M2-1; classes lane F2 repair): the GameMaster completes an
already-bound companion's stored sheet in an ordinary delivered Turn.

The real orchestrator and adjudication pass run on a real database with the
production companion checker, subject loader and scene loader. Oska is
bound before the F2 fix would have asked (no base AC recorded), so the
GameMaster's scene lists ``sheet_completion``; the scripted GameMaster
answers from that listing only. Proved: a Turn that fails after the Writer
writes nothing and the retry completes once, on the same sheet; the same
completion again is refused before narration; the Writer is told no Armor
Class, choice or sheet id."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any
from uuid import UUID

from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import defense
from afterworlds.services.dnd5e_state.turn import load_turn_character
from tests.services.dnd5e_state.conftest import NOW, Table
from tests.services.dnd5e_state.test_companion_advance_turn import (
    ReadingGameMaster,
    _rig,
)
from tests.services.dnd5e_state.test_companion_bind_parity import (
    BARBARIAN,
    DEFAULT,
    _legacy,
    _oska,
    _stored,
    completions,
)
from tests.services.dnd5e_state.test_experience_award_turn import playing, proposals

Seeder = Callable[..., None]


def _listed(scene: dict[str, Any], sheet: UUID) -> dict[str, Any]:
    [me] = [s for s in scene["subjects"] if s["subject_id"] == str(sheet)]
    return me.get("sheet_completion", {})  # type: ignore[no-any-return]


def _completing(sheet: UUID) -> Callable[[dict[str, Any]], Any]:
    def decide(scene: dict[str, Any]) -> Any:
        offered = _listed(scene, sheet)["base_armor_class"]
        # The GameMaster's choice: Unarmored Defense, the higher AC unarmored.
        (pick,) = [k for k in offered if k != DEFAULT]
        return proposals(
            companion_advance={
                "subject": {"kind": "character", "subject_id": str(sheet)},
                "completion": True,
                "picks": [pick],
                "reason": "Oska fights unarmored",
            }
        )

    return decide


def _told(r: Any) -> str:
    return "\n".join(
        e.content for e in r.writer.calls[-1][0].pass_forward_ledger.entries
    )


def test_the_gamemaster_completes_a_bound_companions_base_ac_in_a_turn(
    table: Table, srd_content: Seeder
) -> None:
    story, _ = playing(table, srd_content)
    sheet = _oska(table, story, DEFAULT)
    _legacy(table, sheet, base_armor_class=None)
    legacy = _stored(table, sheet)
    r = _rig(table, story, ReadingGameMaster(decide=_completing(sheet)))
    try:
        r.writer.raise_exc = RuntimeError("the Writer failed")
        assert r.turn().disposition is not PipelineDisposition.DELIVERED
        assert _stored(table, sheet) == legacy  # rolled back whole
        assert completions(table, story) == []  # and its evidence with it
        r.writer.raise_exc = None
        result = r.turn()
        assert (
            result.disposition is PipelineDisposition.DELIVERED
        ), result.pipeline_error_summary
        done = _stored(table, sheet)
        told = _told(r)
        # Repeated: nothing left to complete, refused before narration.
        calls = len(r.writer.calls)
        r.gamemaster.decide = lambda _: proposals(  # type: ignore[attr-defined]
            companion_advance={
                "subject": {"kind": "character", "subject_id": str(sheet)},
                "completion": True,
                "picks": [BARBARIAN],
                "reason": "again",
            }
        )
        again = r.turn()
        assert again.disposition is PipelineDisposition.PIPELINE_ERROR
        assert "change nothing" in (again.pipeline_error_summary or "")
        assert len(r.writer.calls) == calls
        assert len(completions(table, story)) == 1
    finally:
        r.orch.close()
    assert done.sheet_id == sheet and done.revision == legacy.revision + 1
    assert done.state.usage_counters == legacy.state.usage_counters
    assert done.state.hit_points == legacy.state.hit_points
    assert _stored(table, sheet) == done
    with table.factory() as s:  # reloaded in a fresh session
        assert defense.armor_class(load_turn_character(s, sheet, now=NOW)).value == 13
    for private in ("Armor Class", "unarmored", "13", str(sheet)):
        assert private not in told, told


def test_a_recorded_ordinary_base_is_changed_by_the_gamemaster_unprompted(
    table: Table, srd_content: Seeder
) -> None:
    """The route's legacy Oska records the ordinary base, a legal choice that
    stands: nothing is listed as missing, the recorded choice and its legal
    keys are shown apart as optional, and when the GameMaster changes it
    unprompted the completion delivers and the stored AC is 13."""
    story, _ = playing(table, srd_content)
    sheet = _oska(table, story, DEFAULT)
    seen: list[dict[str, Any]] = []
    recorded: list[Any] = []

    def decide(scene: dict[str, Any]) -> Any:
        seen.append(_listed(scene, sheet))
        [me] = [s for s in scene["subjects"] if s["subject_id"] == str(sheet)]
        recorded.append(me.get("recorded_choices"))
        return proposals(
            companion_advance={
                "subject": {"kind": "character", "subject_id": str(sheet)},
                "completion": True,
                "picks": [BARBARIAN],
                "reason": "Oska fights unarmored",
            }
        )

    r = _rig(table, story, ReadingGameMaster(decide=decide))
    try:
        result = r.turn()
    finally:
        r.orch.close()
    assert (
        result.disposition is PipelineDisposition.DELIVERED
    ), result.pipeline_error_summary
    assert seen == [{}]
    assert recorded == [
        {"base_armor_class": {"recorded": DEFAULT, "legal": [DEFAULT, BARBARIAN]}}
    ]
    (row,) = completions(table, story)
    assert row.payload["changes"] == ["base Armor Class: default -> unarmored_defense"]
    with table.factory() as s:
        assert defense.armor_class(load_turn_character(s, sheet, now=NOW)).value == 13


def test_a_completion_is_not_narrated_as_a_level(
    table: Table, srd_content: Seeder
) -> None:
    story, _ = playing(table, srd_content)
    sheet = _oska(table, story, DEFAULT)
    _legacy(table, sheet, base_armor_class=None)
    r = _rig(table, story, ReadingGameMaster(decide=_completing(sheet)))
    try:
        assert r.turn().disposition is PipelineDisposition.DELIVERED
        told = _told(r)
    finally:
        r.orch.close()
    assert "gains a level" not in told, told
