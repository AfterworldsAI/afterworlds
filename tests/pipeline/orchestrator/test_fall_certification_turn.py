"""#231 M1 (CRD Issue 15d): a fall's pinned rules (``capability.FALL_RULES``)
through the delivered Turn, on the plain move into the mill's hidden pit.

A changed governing component of the damage a fall deals, or of the Reaction
Slow Fall spends in a tracked encounter, refuses before the move's die:
nothing rolled, written or paused. The unit coverage, with its over-refusal
controls, is ``tests/pipeline/rpg/test_fall_certification.py``; the accepted
rule landing is ``test_falls_encounter_turn``'s control.
"""

from __future__ import annotations

from typing import Any

import pytest

from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import falls
from afterworlds.pipeline.rpg.models import ActionResolutionError
from afterworlds.pipeline.rpg.spatial_turn import MOVE_REFUSED
from afterworlds.services.dnd5e_state import coordination
from tests.pipeline.orchestrator import test_falls_c24_turn as falls_turn
from tests.pipeline.orchestrator import test_spatial_turn as spatial
from tests.pipeline.orchestrator.test_encounter_movement import _reader
from tests.pipeline.orchestrator.test_falls_c24_turn import (
    _answer,
    _ask,
    _hp,
    _rig,
    _stored,
)
from tests.pipeline.orchestrator.test_falls_encounter_turn import (
    _document,
    _me,
    _reactions,
    _seed,
)
from tests.pipeline.rpg.test_fall_certification import CHANGED, REACTION, _changed
from tests.pipeline.rpg.test_falls_c24 import monk

#: The backend-dice fixture: every 1d6 shows 6, every die recorded.
rolled = falls_turn.rolled


def _refused_before_the_die(rig: Any, sequences: Any, rolled: list[str]) -> None:
    before = rig.revisions()
    result = rig.turn("I walk over to the mill door.")
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    assert MOVE_REFUSED in (result.pipeline_error_summary or "")
    assert rolled == [] and rig.revisions() == before
    assert sequences.current(rig.story_id) is None


def test_a_changed_damage_rule_refuses_the_plain_move_before_its_die(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, rolled: list[str]
) -> None:
    changed = _changed(CHANGED["fall_damage"])
    for rig, sequences in _rig(session_factory, monkeypatch, monk(1), index=changed):
        _refused_before_the_die(rig, sequences, rolled)


def test_a_changed_reaction_refuses_slow_fall_in_an_encounter_before_its_die(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, rolled: list[str]
) -> None:
    for rig, sequences in _rig(
        session_factory,
        monkeypatch,
        monk(4),
        reader=_reader(session_factory),
        index=_changed(REACTION),
    ):
        _seed(rig)
        _refused_before_the_die(rig, sequences, rolled)
        assert not coordination.reaction_spent(_document(rig), _me(rig))


@pytest.mark.parametrize(
    "part", [REACTION, CHANGED["fall_damage"]], ids=["reaction", "damage"]
)
def test_authority_changed_after_the_question_refuses_the_answer(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    rolled: list[str],
    part: tuple[str, str],
) -> None:
    """Asked Slow Fall in an encounter, the mover's authority then changes
    under it: the answer re-resolves the fall, whose certification refuses
    before any effect. Nothing is spent, taken or audited. (A real override
    change also moves the stored binding, which the sequence's reads refuse
    first; this witnesses the certification behind that.)"""
    changed = _changed(part)
    for rig, sequences in _rig(
        session_factory, monkeypatch, monk(4), reader=_reader(session_factory)
    ):
        _seed(rig)
        asked = _ask(rig, sequences)
        assert rolled == ["1d6"]
        monkeypatch.setattr(falls_turn, "c24_index", lambda: changed)
        with pytest.raises(ActionResolutionError) as caught:
            _answer(sequences, asked, falls.USE_SLOW_FALL)
        assert "certified" in str(caught.value) or "differ" in str(caught.value)
        assert _reactions(rig) == [] and spatial._audit_rows(rig) == []
        assert not coordination.reaction_spent(_document(rig), _me(rig))
        assert _hp(_stored(rig)) == 30
        assert rolled == ["1d6"]  # never drawn again
