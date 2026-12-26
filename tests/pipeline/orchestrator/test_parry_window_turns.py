"""CRD Issue 15d (#231 M1): the GameMaster's Parry across a turn start inside
one delivered Turn.

SRD 5.2.1 (Reactions): after taking a Reaction a creature "can't take
another one until the start of its next turn". In a tracked fight (a
Wizard, a Giant Rat, a Knight, by Initiative), one Turn holds the Wizard's
Club on the Knight (``monsters-A-Z.md``:10280, Parry +2), the Wizard's end,
the Rat's turn start and the Rat's Bite on the Knight. Each attack hits the
Knight's AC exactly, so a Parry could turn it:

* parried, the Knight has no Reaction for the Bite (the Rat's turn start is
  not its own): one GameMaster question, and the Bite lands;
* declined, the Knight is asked again on the Bite;
* a Marilith (Reactive) that parried the Club is asked again on the Bite.

The commit spends each take once, in order, as the run did. Authority is the
recorded, selected C27 release (``_c27``). Only the provider and the dice are
scripted.
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any
from uuid import uuid4

import pytest

from afterworlds.models.dnd5e_state import InitiativeEntry, SubjectReference
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state import store as state_store
from tests.pipeline.orchestrator import test_parry_turns as pt
from tests.pipeline.orchestrator import test_spatial_turn as spatial
from tests.pipeline.orchestrator.test_m1_contributor_turns import _club_attack, _me
from tests.pipeline.orchestrator.test_rage_turn import _edge
from tests.pipeline.rpg.test_weapon_attacks import _creature

d20s = pt.d20s
RAT = "animals.giant_rat"
#: The Giant Rat's Bite to hit (``monsters-A-Z.md``).
BITE_BONUS = 5


class _WithRat(pt._Parrying):  # noqa: SLF001
    rat: Any

    def _subject(self, story: Any, ref: Any) -> Any:
        if ref.kind == "creature" and ref.subject_id == self.rat.subject_id:
            with self._factory() as s:
                stored = state_store.get_creature(s, self.rat.subject_id)
            assert stored is not None
            return dataclasses.replace(self.rat, stored=stored)
        return super()._subject(story, ref)


def _fight(session_factory: Any, monkeypatch: pytest.MonkeyPatch) -> Any:
    """The rig of ``test_parry_turns``, a stored Giant Rat beside the Knight,
    and the fight tracked with the Wizard's turn begun."""
    rig, adjudication, knight = pt._rig(session_factory, monkeypatch)  # noqa: SLF001
    adjudication.__class__ = _WithRat
    rat = _creature(RAT, hp=7)
    adjudication.rat = rat  # type: ignore[attr-defined]
    with monkeypatch.context() as m, session_factory() as s:
        m.setattr(state_store, "uuid4", lambda: rat.subject_id)
        state_store.create_creature(
            s, rig.story_id, "Rat", rat.stored.state, rig.sheet.stored.binding, now="t"
        )
        read = coordination.read(s, rig.story_id)
        refs = [
            _me(rig),
            SubjectReference(kind="creature", subject_id=rat.subject_id),
            SubjectReference(kind="creature", subject_id=knight.subject_id),
        ]
        order = tuple(
            InitiativeEntry(subject=r, total=30 - 10 * i) for i, r in enumerate(refs)
        )
        doc, start = coordination.start_encounter(
            read.document, order, encounter_id=uuid4()
        )
        doc, begin = coordination.apply_edge(
            doc, "begin", refs[0], begun_this_turn=False
        )
        coordination.commit(s, read, doc, (start, begin), turn_id=uuid4(), now="t")
        s.commit()
    return rig, adjudication, knight, rat


def _bite(rat: Any, knight: Any) -> dict[str, Any]:
    return {
        "check_label": "The rat bites",
        "subsystem_tag": "attack",
        "visibility": "shown",
        "operation": "creature_attack",
        "creature_attack": {
            "attacker": {"kind": "creature", "subject_id": str(rat.subject_id)},
            "entry": "Bite",
            "target": {"kind": "creature", "subject_id": str(knight.subject_id)},
            "range": "within_reach",
            "cover": "none",
            "attacker_light": "bright",
            "target_light": "bright",
            "allies_within_5_feet_of_target": [],
            "target_within_5_feet": True,
        },
    }


def _knight_spent(rig: Any, knight: Any) -> bool:
    with rig.session_factory() as s:
        document = coordination.read(s, rig.story_id).document
    ref = SubjectReference(kind="creature", subject_id=knight.subject_id)
    return coordination.reaction_spent(document, ref)


@pytest.mark.parametrize("first", ["take", "decline"])
def test_one_parry_per_window_across_another_combatants_turn_start(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    d20s: list[int],
    first: str,
) -> None:
    rig, adjudication, knight, rat = _fight(session_factory, monkeypatch)
    try:
        club_bonus = 1  # this Wizard's Club, as test_parry_turns calibrates it
        ac = 18  # monsters-A-Z.md Knight
        d20s.extend([ac - club_bonus, ac - BITE_BONUS])
        adjudication.gm.answers = [(first, "Longsword"), ("take", "Longsword")]
        adjudication.rolls = [
            _club_attack(knight),
            _edge("end_turn", _me(rig)),
            _edge(
                "begin_turn",
                SubjectReference(kind="creature", subject_id=rat.subject_id),
            ),
            _bite(rat, knight),
        ]
        delivered = rig.turn("I swing my club at the knight.")
        assert (
            delivered.disposition is PipelineDisposition.DELIVERED
        ), delivered.pipeline_error_summary
        asked = [
            json.loads(q.rendered_blocks[-1].text.split("\n")[1])[0]
            for q in adjudication.gm.asked
        ]
        # Parried: no second question (the Reaction is spent until the
        # Knight's own turn). Declined: asked again on the Bite.
        assert [q["roll"]["label"] for q in asked] == (
            ["Club attack"] if first == "take" else ["Club attack", "Bite attack"]
        )
        assert d20s.drawn.count("1d20") == 2  # type: ignore[attr-defined]
        club, bite = [
            r
            for r in spatial._audit_rows(rig)  # noqa: SLF001
            if r.check_label in ("Club attack", "The rat bites")
        ]
        assert club.outcome == ("failure" if first == "take" else "success")
        assert bite.outcome == ("failure" if first == "decline" else "success")
        # Committed once, from the store.
        assert _knight_spent(rig, knight)
        assert pt._knight_hp(session_factory, knight) < pt._HP  # noqa: SLF001
    finally:
        rig.orch.close()


MARILITH = "monsters.marilith.marilith"


def test_a_marilith_parries_again_on_the_next_turn_of_combat(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, d20s: list[int]
) -> None:
    """Reactive (C27 ``creature_reaction_allowance``): one Reaction on every
    turn of combat, so the Rat's turn gives the Marilith a second Parry
    after its first on the Wizard's, and the commit accepts both takes."""
    monkeypatch.setattr(pt, "KNIGHT", MARILITH)
    monkeypatch.setattr(pt, "_c27", lambda holder: holder)
    rig, adjudication, marilith, rat = _fight(session_factory, monkeypatch)
    try:
        ac = 16  # monsters-A-Z.md Marilith
        d20s.extend([ac - 1, ac - BITE_BONUS])
        adjudication.gm.answers = [("take", "Longsword"), ("take", "Longsword")]
        adjudication.rolls = [
            _club_attack(marilith),
            _edge("end_turn", _me(rig)),
            _edge(
                "begin_turn",
                SubjectReference(kind="creature", subject_id=rat.subject_id),
            ),
            _bite(rat, marilith),
        ]
        delivered = rig.turn("I swing my club at the marilith.")
        assert (
            delivered.disposition is PipelineDisposition.DELIVERED
        ), delivered.pipeline_error_summary
        assert len(adjudication.gm.asked) == 2
        rows = [
            r
            for r in spatial._audit_rows(rig)  # noqa: SLF001
            if r.check_label in ("Club attack", "The rat bites")
        ]
        assert [r.outcome for r in rows] == ["failure", "failure"]
        assert _knight_spent(rig, marilith)
        assert pt._knight_hp(session_factory, marilith) == pt._HP  # noqa: SLF001
    finally:
        rig.orch.close()
