"""CRD Issue 15d (#231 M1, AC6): a shown Turn's adjudication refusal, as the
party reads it through the delivered Turn (:mod:`.rpg.disclosure`).

The GameMaster moves the goblin, and the pass can't read it: the Turn is
refused before any die, its precise text naming the goblin by uuid. A goblin
the party sees is named as the party sees it; a hidden one leaves a generic
refusal with a next step, its precise text logged. An ordinary move by the
same goblin is delivered. Nothing is committed by a refusal.
"""

from __future__ import annotations

import logging
from functools import partial
from typing import Any

import pytest

from afterworlds.mapper import fixture
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.orchestrator.service import _moved
from afterworlds.pipeline.rpg import disclosure
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.falls import FallRefused
from afterworlds.pipeline.rpg.spatial_turn import MOVE_REFUSED
from tests.pipeline.orchestrator import test_creature_move_turn as yard
from tests.pipeline.orchestrator import test_spatial_turn as spatial_rig
from tests.pipeline.orchestrator.test_encounter_movement import _kinds
from tests.pipeline.orchestrator.test_m1_move_disclosure_turn import _hide_goblin
from tests.rpg_characters import srd_character


@pytest.mark.parametrize("hidden", [True, False], ids=["unseen", "seen"])
def test_a_refusal_names_a_creature_only_as_the_party_sees_it(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    hidden: bool,
) -> None:
    if hidden:
        _hide_goblin(monkeypatch)
    rig, adjudication, goblin = yard._setup(session_factory)  # noqa: SLF001
    real = adjudication._subject  # noqa: SLF001

    def unread(story: Any, ref: Any) -> Any:
        if ref.kind == "creature":
            raise LookupError(f"creature {ref.subject_id} not found")
        return real(story, ref)

    try:
        # The pass reads the goblin and can't: its refusal names it by uuid.
        adjudication._subject = unread  # type: ignore[method-assign]  # noqa: SLF001
        adjudication.rolls = [yard._move(goblin, "F8")]  # noqa: SLF001
        before = rig.revisions()
        with caplog.at_level(logging.WARNING, logger=disclosure.__name__):
            result = rig.turn("I wait.")
        assert result.disposition is PipelineDisposition.PIPELINE_ERROR
        assert rig.revisions() == before
        assert _kinds(rig) == ["start_encounter", "begin"]
        summary = result.pipeline_error_summary or ""
        assert str(goblin.subject_id) not in summary, summary
        if hidden:
            assert disclosure.GENERIC in summary, summary
            assert "goblin" not in summary.lower(), summary
            # The precise refusal is kept for diagnosis.
            assert str(goblin.subject_id) in caplog.text
        else:
            assert "goblin warrior could not be read" in summary, summary
            assert disclosure.GENERIC not in summary
    finally:
        rig.orch.close()


def test_an_ordinary_move_of_the_same_goblin_is_delivered(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Control: the redaction never touches a Turn that resolves."""
    _hide_goblin(monkeypatch)
    rig, adjudication, goblin = yard._setup(session_factory)  # noqa: SLF001
    try:
        adjudication.rolls = [yard._move(goblin, "F8")]  # noqa: SLF001
        result = rig.turn("I wait.")
        assert result.disposition is PipelineDisposition.DELIVERED, result
    finally:
        rig.orch.close()


@pytest.mark.parametrize("hidden", [True, False], ids=["unseen", "seen"])
def test_a_charge_the_map_contradicts_tells_the_party_no_distance(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    hidden: bool,
) -> None:
    """The GameMaster's charge ``read`` outside the planner (#231 M1, AC6):
    the attacker, unmoved, is stated to have charged. The party is told the
    statement differs from the map and what to do, never how far the
    attacker moved; the distance is logged on the refusal's cause."""
    monkeypatch.setattr(yard, "GOBLIN_TEMPLATE", "animals.rhinoceros")
    # The hero's token is the rig's own character (test_trampling_charge_turn).
    hero_sheet = srd_character()
    monkeypatch.setattr(spatial_rig, "srd_character", lambda: hero_sheet)
    monkeypatch.setattr(
        fixture,
        "FixtureRefs",
        partial(fixture.FixtureRefs, hero_ref=f"character:{hero_sheet.sheet_id}"),
    )
    if hidden:
        _hide_goblin(monkeypatch)
    rig, adjudication, rhino = yard._setup(session_factory)  # noqa: SLF001
    try:
        hero = {"kind": "character", "subject_id": str(rig.sheet.sheet_id)}
        gore = {
            "check_label": "The rhinoceros gores",
            "subsystem_tag": "attack",
            "visibility": "shown",
            "operation": "creature_attack",
            "creature_attack": {
                "attacker": {"kind": "creature", "subject_id": str(rhino.subject_id)},
                "entry": "Gore",
                "target": hero,
                "range": "within_reach",
                "cover": "none",
                "attacker_light": "bright",
                "target_light": "bright",
                "target_within_5_feet": True,
                "moved_straight_toward_target": True,
            },
        }
        adjudication.rolls = [gore]
        before = rig.revisions()
        with caplog.at_level(logging.WARNING, logger=disclosure.__name__):
            result = rig.turn("I brace for the charge.")
        assert result.disposition is PipelineDisposition.PIPELINE_ERROR
        assert rig.revisions() == before
        summary = result.pipeline_error_summary or ""
        assert summary.startswith("adjudication pass failed: [invalid_selection] ")
        assert "differs from the route the map records" in summary, summary
        assert "map decides" in summary and "feet" not in summary, summary
        assert str(rhino.subject_id) not in summary
        assert "on the map the attacker moved 0 feet" in caplog.text
    finally:
        rig.orch.close()


#: The whole summary of a move held on what the party can't see: a hidden
#: pit's fall, an unseen reactor, a seen reactor's Reaction state. Delivered
#: Turns of each assert it exactly (``test_m1_move_disclosure_turn``,
#: ``test_falls_encounter_turn``, ``test_relentless_fall_turn``,
#: ``test_m1_reactive_turn``), so no prefix or kind marks the pit.
HELD = f"movement resolution failed: [unsupported_capability] {MOVE_REFUSED}"


def test_a_paused_move_s_fall_reads_as_its_other_refusals() -> None:
    """The paused-move remainder keeps its own prefix for a fall too, so a
    fall there reads as an unseen reactor there."""
    rest = "the rest of the paused move could not be resolved"
    fall = FallRefused(RefusalKind.UNSUPPORTED_CAPABILITY, "the move could not be")
    reactor = AdjudicationRefusal(RefusalKind.UNSUPPORTED_CAPABILITY, MOVE_REFUSED)
    assert (
        _moved(fall, rest)
        == _moved(reactor, rest)
        == HELD.replace("movement resolution failed", rest)
    )
    assert _moved(fall) == _moved(reactor) == HELD
    plain = AdjudicationRefusal(RefusalKind.INVALID_SELECTION, "route blocked")
    assert _moved(plain) == f"movement resolution failed: {plain}"
