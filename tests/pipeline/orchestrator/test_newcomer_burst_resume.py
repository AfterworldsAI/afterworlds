"""CRD Issue 15d (#231 M1, C27): a newcomer Sphinx of Wonder's Burst of
Ingenuity on a player-rolled Initiative, across pause, reload and delivery.

The two paths ``test_initiative_burst_turn`` proves apart meet here: the
GameMaster names a sphinx by its stat block (a placeholder: code mints the
permanent id from the announcing Turn) and the story's dice are the
Fighter's. The start pauses for the Fighter's own die, which is reported
through a fresh action-resolution service (a reload). The sphinx's die is
drawn once on backend dice (15): at the report, or on delivery when the
GameMaster's question on the Fighter's die is held before it. The question
stays private across a second reload, and the delivering Turn asks it (once
per holder and roll) and creates the sphinx once, under the id minted on the
announcing Turn, with the answered use in the state it is created with.
Range is stated through the placeholder in ``reaction_coverage``: the
newcomer answering the Fighter's roll, or the story's stored sphinx answering
the newcomer's.

The Writer's Initiative line gives the stored totals truthfully (the Owner
accepts the numerical anomaly of an unexplained +2) and names no sphinx, no
trait, no hidden holder and no id. Both combatants are seen here: an unseen
combatant (a hidden map token) is not exercised.
"""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID, uuid4, uuid5

import pytest
import sqlalchemy as sa

from afterworlds.models.dnd5e_state import SubjectReference
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import burst
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state import store as state_store
from tests.pipeline.orchestrator import test_gamemaster_resume_turn as resume
from tests.pipeline.orchestrator import test_initiative_burst_turn as init
from tests.pipeline.orchestrator import test_reaction_choice_turns as choices
from tests.pipeline.orchestrator.test_m1_contributor_turns import _read
from tests.pipeline.orchestrator.test_relentless_fall_turn import rolled  # noqa: F401

_D20 = 15  # every backend d20
_FACE = 9  # the Fighter's reported die
_UNSEEN = init._DISCLOSING  # noqa: SLF001 - "quill": the stored holder


def _creatures(session_factory: Any, rig: Any) -> list[str]:
    from afterworlds.persistence.orm.dnd5e_state import Dnd5eCreatureORM

    with session_factory() as s:
        return list(
            s.scalars(
                sa.select(Dnd5eCreatureORM.creature_id).where(
                    Dnd5eCreatureORM.story_id == str(rig.story_id)
                )
            )
        )


def _uses(made: Any) -> int:
    return sum(
        c.expended
        for c in made.state.usage_counters or ()
        if c.counter_id.endswith(burst.ENTRY)
    )


def _questions(gm: Any) -> list[dict[str, Any]]:
    return [
        q
        for asked in gm.asked
        for q in json.loads(asked.rendered_blocks[-1].text.split("\n")[1])
    ]


def _reloaded(rig: Any, adjudication: Any, sequences: Any, session_factory: Any) -> Any:
    """A fresh action-resolution service over the same store: nothing held
    in memory carries the paused sequence."""
    from afterworlds.pipeline.rpg.dice import SystemRandomDiceService
    from afterworlds.pipeline.rpg.sequence import ActionResolutionService

    fresh = ActionResolutionService(
        adjudication,
        sequences._adapter,  # noqa: SLF001
        SystemRandomDiceService(),
        session_factory,
        sequences._sheet,  # noqa: SLF001
    )
    rig.orch._rpg_sequence_service = fresh  # noqa: SLF001
    return fresh


@pytest.mark.parametrize("holder", ["newcomer", "stored"])
@pytest.mark.parametrize("answer", ["take", "decline"])
def test_a_newcomer_sphinxs_burst_on_player_rolled_initiative_survives_a_reload(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    rolled: list[str],  # noqa: F811
    holder: str,
    answer: str,
) -> None:
    rig, adjudication, stored, sequences, gm = resume._rig(  # noqa: SLF001
        session_factory, monkeypatch, [answer, answer]
    )
    init._known_only(monkeypatch, adjudication)  # noqa: SLF001
    init._packageless(monkeypatch, rig, stored.index)  # noqa: SLF001
    try:
        me = init._ref("character", rig.sheet.sheet_id)  # noqa: SLF001
        placeholder = uuid4()
        new = init._ref("creature", placeholder)  # noqa: SLF001
        start = init._entry("start_encounter", [me, new], [me, new])  # noqa: SLF001
        start["encounter"]["newcomers"] = [
            {"subject": new, "name": "Riddle", "template": burst.SPHINX_OF_WONDER}
        ]
        if holder == "newcomer":
            # Through the placeholder: the arriving sphinx is within 30 feet
            # of the Fighter; the stored one stands out of everyone's range.
            start["reaction_coverage"] = [{"holder": new, "rollers": [me]}]
        else:
            # The stored sphinx, outside the fight, within 30 feet of the
            # arrival (named by its placeholder) and not of the Fighter.
            it = init._ref("creature", stored.subject_id)  # noqa: SLF001
            start["reaction_coverage"] = [{"holder": it, "rollers": [new]}]
        adjudication.rolls = [start]
        before = _creatures(session_factory, rig)

        announced = rig.turn("A sphinx lands on the road. We fight.")
        assert (
            announced.disposition is PipelineDisposition.DELIVERED
        ), announced.pipeline_error_summary
        assert rolled == [] and gm.asked == []
        assert _creatures(session_factory, rig) == before  # nothing made yet
        assert _read(session_factory, rig.story_id).document.encounter is None
        init._undisclosed(announced, stored)  # noqa: SLF001
        # Nothing re-proposes: the paused sequence carries the entry.
        adjudication.rolls = []

        # Reload: a fresh service reads the pending player roll from the store.
        first = _reloaded(rig, adjudication, sequences, session_factory)
        ready = resume._report(first, rig, face=_FACE)  # noqa: SLF001
        # The newcomer may answer the Fighter's die: that question is held
        # first, and the sphinx's own die is drawn after it on delivery.
        # Otherwise its die is drawn here; either way, once in all.
        assert gm.asked == []
        assert rolled == ([] if holder == "newcomer" else ["1d20"]), rolled
        assert _creatures(session_factory, rig) == before

        # Reload again: the GameMaster's question is held privately, never
        # offered to the Sojourner as a pending decision.
        second = _reloaded(rig, adjudication, first, session_factory)
        view = second.current(rig.story_id)
        assert view is not None and view.sequence_id == ready.sequence_id
        assert view.interaction_phase is ready.interaction_phase
        assert view.interaction_phase.value == "ready_for_narration"
        assert view.pending_decision is None and view.pending_roll is None
        resumed = choices._resume(rig, ready)  # noqa: SLF001
        assert (
            resumed.disposition is PipelineDisposition.DELIVERED
        ), resumed.pipeline_error_summary
        assert rolled == ["1d20"]  # the sphinx's die, drawn once in all
        questions = _questions(gm)
        assert questions, "the GameMaster is asked on the delivering Turn"

        # Created once, with the permanent id the announcing Turn minted.
        after = _creatures(session_factory, rig)
        [made_id] = sorted(set(after) - set(before))
        assert len(after) == len(before) + 1
        minted = uuid5(announced.turn_id, str(placeholder))
        assert made_id == str(minted)
        document = _read(session_factory, rig.story_id).document
        assert document.encounter is not None
        order = {
            (e.subject.kind, str(e.subject.subject_id)): e.total
            for e in document.encounter.order
        }
        assert set(order) == {
            ("character", str(rig.sheet.sheet_id)),
            ("creature", made_id),
        }
        with session_factory() as s:
            made = state_store.get_creature(s, UUID(made_id))
        assert made is not None and made.display_name == "Riddle"

        # Who was asked, and what a take changed.
        took = answer == "take"
        rows = {
            tuple(json.loads(r.raw_rolls_json)): r
            for r in choices._audits(session_factory, rig)  # noqa: SLF001
        }
        fighter_row, sphinx_row = rows[(_FACE,)], rows[(_D20,)]
        choices._explained(fighter_row, _FACE)  # noqa: SLF001
        choices._explained(sphinx_row, _D20)  # noqa: SLF001
        mine = fighter_row.total - sum(
            choices._reaction_modifiers(fighter_row)  # noqa: SLF001
        )
        theirs = _D20 + init._modifier(stored)  # noqa: SLF001 - same stat block
        fighter, quill = str(rig.sheet.sheet_id), str(stored.subject_id)
        asked_as = [
            (q["holder"]["subject_id"], q["roll"]["roller"]["subject_id"])
            for q in questions
        ]
        if holder == "newcomer":
            # It may answer the Fighter's die (stated through its placeholder)
            # and its own. A take on the Fighter's spends its one Reaction, so
            # its own is never asked; a decline leaves it to ask again.
            expected = [(made_id, fighter)] + [(made_id, made_id)] * (not took)
            fighter_bonus, sphinx_bonus = [2] * took, []
            uses = {made_id: int(took), quill: 0}
        else:
            # The stored sphinx and the arrival each answer the arrival's die
            # (in either order: two holders of one roll): two creatures'
            # Reactions, so two takes add +4, the second asked seeing the
            # total as it then stands.
            expected = [(quill, made_id), (made_id, made_id)]
            asked_as, expected = sorted(asked_as), sorted(expected)
            assert questions[1]["roll"]["total"] == theirs + 2 * took
            fighter_bonus, sphinx_bonus = [], [2, 2] * took
            uses = {made_id: int(took), quill: int(took)}
        assert asked_as == expected, asked_as
        mine += sum(fighter_bonus)
        theirs += sum(sphinx_bonus)
        assert choices._reaction_modifiers(fighter_row) == fighter_bonus  # noqa: SLF001
        assert choices._reaction_modifiers(sphinx_row) == sphinx_bonus  # noqa: SLF001
        assert order[("character", fighter)] == mine
        assert order[("creature", made_id)] == theirs
        assert _uses(made) == uses[made_id]
        assert choices._expended(session_factory, stored) == uses[quill]  # noqa: SLF001
        # The arrival starts the fight with its Reaction spent after a take.
        # (Only combatants' Reactions are tracked: coordination.take_reaction
        # refuses one outside the order, so the stored bystander's is its use.)
        ref = SubjectReference(kind="creature", subject_id=UUID(made_id))
        assert coordination.reaction_spent(document, ref) is bool(uses[made_id])

        # The Writer's line: truthful totals, no sphinx, trait, hidden
        # holder or id.
        [line] = [
            v.player_facing_summary
            for v in resumed.rpg_adjudication_result.writer_views
            if "Initiative:" in v.player_facing_summary
        ]
        assert f"you {mine}" in line and f"Riddle {theirs}" in line, line
        lowered = line.lower()
        for word in _UNSEEN:
            assert word not in lowered, line
        for ident in (made_id, str(stored.subject_id), str(placeholder)):
            assert ident not in lowered, line
        init._undisclosed(resumed, stored)  # noqa: SLF001

        # A replayed resume asks nothing, draws nothing and makes nothing.
        asked = len(gm.asked)
        again = choices._resume(rig, ready)  # noqa: SLF001
        assert again.disposition is PipelineDisposition.PIPELINE_ERROR
        assert len(gm.asked) == asked and rolled == ["1d20"]
        assert _creatures(session_factory, rig) == after
    finally:
        rig.orch.close()
