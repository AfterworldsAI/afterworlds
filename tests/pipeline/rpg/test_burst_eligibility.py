"""CRD Issue 15d (#231 M1): Burst of Ingenuity's eligibility is judged again
on the state each die is rolled in (``service._bind_responders``).

The preflight cannot know whether a timed Incapacitated condition lapses at
an edge later in the Turn, so it plans the holder (``burst.answers`` with
``edges``). The edges' own expirations are applied before each later
operation (``adapter._expired`` → ``turn.advanced``), so binding reads the
actual state: a Stunned sphinx (Stunned includes Incapacitated, which bars
Reactions) is never asked while still Stunned, and is asked once its
Stunned has really ended.
"""

from __future__ import annotations

import dataclasses
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import DurationKind
from afterworlds.models.dnd5e_state import (
    ConditionInstance,
    EffectEnd,
    SubjectReference,
    TurnBoundEnd,
)
from afterworlds.models.enums import ConditionVisibility
from afterworlds.pipeline.rpg.mastery import reference
from tests.pipeline.rpg.test_ac1_contributor_comparison import _choosing
from tests.pipeline.rpg.test_burst_of_ingenuity import (
    CLIMB,
    _fighter,
    _roster,
    _sphinx,
    _stating,
    _turn_edge,
)


def _stunned_until_start_of(sphinx: Any, of: SubjectReference) -> Any:
    """*sphinx* Stunned until the start of *of*'s next turn."""
    stunned = ConditionInstance(
        instance_id="stun",
        condition="stunned",  # type: ignore[arg-type]
        visibility=ConditionVisibility.VISIBLE,
        ends=EffectEnd(
            kind=DurationKind.SPECIAL, turn=TurnBoundEnd(boundary="start", of=of)
        ),
    )
    state = sphinx.stored.state.model_copy(update={"conditions": (stunned,)})
    return dataclasses.replace(
        sphinx, stored=dataclasses.replace(sphinx.stored, state=state)
    )


def _run(lapses: bool, answers: list[str]) -> dict[str, Any]:
    """A climb, the Fighter's end, the sphinx's own turn start, a climb. The
    sphinx's Stunned ends at that start (*lapses*) or at the start of the
    Fighter's next turn (it survives the Turn)."""
    fighter = _fighter()
    plain = _sphinx(spent=0)
    sphinx = _stunned_until_start_of(
        plain, reference(plain) if lapses else reference(fighter)
    )
    roster = _roster(fighter, sphinx, begun=fighter)
    turn = [
        _stating(CLIMB, sphinx),
        _turn_edge("end_turn", fighter),
        _turn_edge("begin_turn", sphinx),
        _stating(CLIMB, sphinx),
    ]
    return _choosing(fighter, turn, (), (sphinx,), roster, answers)


def test_a_stunned_sphinx_is_asked_only_after_its_stun_really_lapses() -> None:
    """Stunned until the start of its own turn: the climb before that start
    rolls unasked (still Incapacitated); the climb after it is asked and the
    take adds 2. One question, one take."""
    out = _run(lapses=True, answers=["take"])
    assert out["rolled"] and not out["unasked"]
    assert len(out["asked"]) == 1, out["asked"]
    taken = [r for r in out["reactions"] if r]
    assert len(taken) == 1 and taken[0][0]["added"] == 2, taken


@pytest.mark.parametrize("answers", [[], ["take"]])
def test_a_stun_that_survives_an_unrelated_edge_is_never_asked(
    answers: list[str],
) -> None:
    """Stunned until the start of the Fighter's next turn: the sphinx's own
    turn start does not end it, so neither climb asks the sphinx and no
    Burst is taken, even with a take scripted."""
    out = _run(lapses=False, answers=answers)
    assert out["rolled"] and out["asked"] == [], out["asked"]
    assert not [r for r in out["reactions"] if r]
