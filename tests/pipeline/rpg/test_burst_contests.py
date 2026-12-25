"""Burst of Ingenuity on a contest's checks (CRD Issue 15d, #231 M1).

A contest's check is an ability check (``play.d20_tests/contest``), so a
Sphinx of Wonder's Burst (``monsters-A-Z.md``:15976, "the sphinx or another
creature within 30 feet makes an ability check") can answer either
participant's die. Range is per roller: the top-level
``RollProposal.reaction_coverage``. The comparison reads the bonus, and the
record states the take. The S1 contest authority is applied in memory only
(``s1_index``), the sphinx bound to the selected C27 release.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from afterworlds.models.dnd5e_state import (
    ActiveTurn,
    SubjectReference,
    TurnCoordination,
)
from afterworlds.models.enums import DiceHandling
from afterworlds.models.rpg import ReactionCoverage, RollProposal, SubjectRef
from afterworlds.pipeline.rpg import burst
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.services.dnd5e_state.coordination import StoredCoordination
from tests.pipeline.rpg.test_burst_of_ingenuity import _sphinx, _undisclosed
from tests.pipeline.rpg.test_contests import APE, _contest, _creature, _Dice, _wizard


def _ref(subject: Any) -> SubjectRef:
    kind = "character" if subject.__class__.__name__ == "TurnCharacter" else "creature"
    return SubjectRef(kind=kind, subject_id=subject.subject_id)


def _with(
    proposal: RollProposal,
    named: tuple[Any, ...] | None = (),
    cover: tuple[tuple[Any, tuple[Any, ...]], ...] = (),
) -> RollProposal:
    return proposal.model_copy(
        update={
            "auras_in_range": None if named is None else tuple(map(_ref, named)),
            "reaction_coverage": (
                tuple(
                    ReactionCoverage(holder=_ref(h), rollers=tuple(map(_ref, rs)))
                    for h, rs in cover
                )
                or None
            ),
        }
    )


def _run(
    proposal: RollProposal | list[RollProposal],
    sphinx: Any,
    ape: Any,
    wizard: Any,
    answers: tuple[str, ...] = (),
) -> tuple[Any, list[str]]:
    proposals = proposal if isinstance(proposal, list) else [proposal]
    from afterworlds.pipeline.provider._models import ProviderToolCallPart
    from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
    from afterworlds.pipeline.rpg.caller import DECIDE_REACTION_TOOL_NAME
    from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
    from tests.pipeline.rpg.test_adjudication_service import (
        _STORY_ID,
        _TURN_ID,
        _FakeProvider,
        _make_assembled,
        _make_session,
    )

    left, asked = list(answers), []

    class _Deciding(_FakeProvider):  # type: ignore[misc]
        def call(self, request: Any) -> Any:
            result = super().call(request)
            if request.forced_tool_name != DECIDE_REACTION_TOOL_NAME:
                return result
            asked.append(request.rendered_blocks[-1].text)
            decision = {"question": 0, "decision": left.pop(0), "weapon": None}
            part = ProviderToolCallPart(
                tool_name=DECIDE_REACTION_TOOL_NAME,
                tool_input={"decisions": [{**decision, "basis": "contest probe"}]},
            )
            return result.model_copy(update={"content_parts": [part]})

    me = SubjectReference(kind="character", subject_id=wizard.subject_id)
    document = TurnCoordination(
        active=ActiveTurn(subject=me, instance=1), next_instance=2
    )
    by_id = {str(s.subject_id): s for s in (wizard, ape, sphinx)}
    result = RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        subject_loader=lambda _story, ref: by_id[str(ref.subject_id)],
        coordination_loader=lambda _story: StoredCoordination(_STORY_ID, 1, document),
        template_loader=lambda _story, keys: [
            s for s in (sphinx,) if s.stored.state.template_record_key in keys
        ],
    ).adjudicate(
        _make_assembled(),
        _make_session(DiceHandling.AI_ROLLS),
        wizard,
        _Dice(10, 10, 10),
        provider=_Deciding(
            [p.model_dump(mode="json", exclude_none=True) for p in proposals]
        ),
        story_id=_STORY_ID,
        originating_turn_id=_TURN_ID,
        sequences=True,
    )
    assert not left, left
    return result, asked


def _caught(call: Any) -> AdjudicationRefusal:
    with pytest.raises(AdjudicationRefusal) as caught:
        call()
    return caught.value


@pytest.mark.parametrize("answer", ["take", "decline"])
def test_a_sphinx_near_the_resister_answers_its_contest_check(answer: str) -> None:
    """Stated per roller near the ape only: after the dice the GameMaster is
    asked once, about the ape's check. A take adds 2 to the ape's total in
    the comparison and on the record's side, spends one use and the
    Reaction; the wizard's side is as rolled. A decline changes nothing."""
    wizard, ape, sphinx = _wizard(), _creature(APE), _sphinx(spent=0)
    proposal = _with(_contest(wizard, ape), cover=((sphinx, (ape,)),))
    result, asked = _run(proposal, sphinx, ape, wizard, (answer,))
    [question] = asked
    assert str(ape.subject_id) in question and str(sphinx.subject_id) in question
    [record] = [r for r in result.proposals if r.contest_resolution is not None]
    sides = json.loads(record.modifiers_json)
    base, _ = _run(_with(_contest(wizard, ape), ()), sphinx, ape, wizard)
    [plain] = [r for r in base.proposals if r.contest_resolution is not None]
    before = json.loads(plain.modifiers_json)
    added = 2 if answer == "take" else 0
    assert sides["resister"]["total"] == before["resister"]["total"] + added
    assert sides["initiator"]["total"] == before["initiator"]["total"]
    totals = {
        str(p.subject.subject_id): p.total
        for p in record.contest_resolution.participants
    }
    assert totals[str(ape.subject_id)] == sides["resister"]["total"]
    decided = sides["reaction_decisions"]
    assert [d["decision"] for d in decided] == [answer]
    on_sphinx = [e for e in record.sheet_effects if e.subject_id == sphinx.subject_id]
    if answer == "take":
        [take] = sides["reactions"]
        assert (take["added"], take["chooser"]) == (2, "gamemaster")
        assert [str(r.subject_id) for r in record.reactions_taken] == [
            str(sphinx.subject_id)
        ]
        assert len(on_sphinx) == 1
    else:
        assert "reactions" not in sides and not record.reactions_taken
        assert not on_sphinx


def test_a_replayed_contest_keeps_the_resolution_on_its_answer() -> None:
    """The GameMaster declines on the resister's die, the step that completes
    the contest, so the combined resolution rides on that answer. The
    climb's later question (the Reaction is unspent) restarts the run and
    the contest replays from the accepted steps: the record still carries
    the resolution its completing step holds, naming the participants'
    actual steps (Group 17), never a second one of its own."""
    contest_answer = "decline"
    from tests.pipeline.rpg.test_burst_of_ingenuity import CLIMB
    from tests.pipeline.rpg.test_prose_holds import _stating

    wizard, ape, sphinx = _wizard(), _creature(APE), _sphinx(spent=0)
    contest = _with(_contest(wizard, ape), cover=((sphinx, (ape,)),))
    result, asked = _run(
        [contest, _stating(CLIMB, sphinx)],
        sphinx,
        ape,
        wizard,
        (contest_answer, "decline"),
    )
    assert len(asked) == 2
    [record] = [r for r in result.proposals if r.contest_resolution is not None]
    done = result.completed_sequence
    assert done is not None and result.sequence is None
    carried = [
        (s.roll or s.decision).contest_resolution
        for s in done.steps
        if (s.roll or s.decision) is not None
        and (s.roll or s.decision).contest_resolution is not None
    ]
    assert carried == [record.contest_resolution]
    rolled = [s.roll.snapshot.step_id for s in done.steps if s.roll is not None][:2]
    assert [p.step_id for p in record.contest_resolution.participants] == rolled


def test_a_contest_range_named_once_is_ambiguous_and_unstated_is_asked() -> None:
    """``auras_in_range`` naming the sphinx says it is near *a* participant,
    not which: refused before any die, pointing to ``reaction_coverage``.
    Unstated, the range is asked. Stated empty, the contest rolls with no
    question. No refusal names the sphinx or its trait."""
    wizard, ape, sphinx = _wizard(), _creature(APE), _sphinx(spent=0)
    named = _caught(
        lambda: _run(_with(_contest(wizard, ape), (sphinx,)), sphinx, ape, wizard)
    )
    assert named.kind is RefusalKind.INVALID_SELECTION
    assert "reaction_coverage" in named.detail
    unstated = _caught(
        lambda: _run(_with(_contest(wizard, ape), None), sphinx, ape, wizard)
    )
    assert unstated.kind is RefusalKind.MISSING_STATE
    assert unstated.detail == burst._ASKED  # noqa: SLF001
    for refusal in (named, unstated):
        _undisclosed(refusal, sphinx)
    result, asked = _run(_with(_contest(wizard, ape), ()), sphinx, ape, wizard)
    assert not asked and result.proposals


def test_a_historic_proposal_dump_reads_with_no_top_level_coverage() -> None:
    """The field is optional: a proposal dumped before it reads as unstated,
    and one without it dumps as before (``exclude_none``)."""
    proposal = _contest(_wizard(), _creature(APE))
    dumped = proposal.model_dump(mode="json", exclude_none=True)
    assert "reaction_coverage" not in dumped
    assert RollProposal.model_validate(dumped).reaction_coverage is None


def test_reaction_coverage_on_an_operation_that_does_not_read_it_refuses() -> None:
    """A top-level ``reaction_coverage`` is read by a contest and an
    encounter's Initiative only; on any other operation it is never dropped
    silently."""
    from tests.pipeline.rpg.test_burst_of_ingenuity import CLIMB

    sphinx, ape = _sphinx(spent=0), _creature(APE)
    climb = _with(CLIMB, (), ((sphinx, (ape,)),))
    refusal = _caught(lambda: burst.coverage(climb, [str(sphinx.subject_id)]))
    assert refusal.kind is RefusalKind.INVALID_SELECTION
