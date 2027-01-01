"""CRD Issue 15d (#231 M2): Uncanny Dodge and Deflect Attacks on delivered
Turns, through the orchestrator, the real adjudication pass and the
action-resolution sequence, on the selected release (C28) as recorded
and certified: nothing injected.

* The hero's Deflect Attacks: the wolf's Bite hits a Monk 3 in a tracked
  fight; the player is asked after the damage dice, takes it (the reduction
  covers the Bite) and redirects it at the wolf, which fails its save. The
  resume delivers both answers without redrawing the Bite: no Hit Points
  lost, one Focus Point and the Reaction spent, the wolf damaged, each read
  back from the store; a replayed resume is refused and spends nothing.
  Hidden, neither question nor any view names the Bite, its damage type or
  the wolf's id.
* A companion's Uncanny Dodge: the GameMaster's choice, never the player's;
  the halved Bite lands on the companion's own row, the hero untouched.

Reuses the Retaliation Turn's world (``test_retaliation_turn``, its index
and hero builder pointed at the selected release's Monk) and the companion world
(``test_m2_companion_recovery_turns``).
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from afterworlds.entitlement.enums import RuntimeAccessPath
from afterworlds.ingestion.mechanical.representation import DieSize
from afterworlds.models.dnd5e_state import HitPoints
from afterworlds.models.rpg import DiceResult, MechanicalDecisionSubmission
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import hit_defense
from afterworlds.pipeline.rpg.dice import SystemRandomDiceService
from tests.pipeline.orchestrator import test_companion_turn as party
from tests.pipeline.orchestrator import test_retaliation_turn as turn
from tests.pipeline.orchestrator import test_spatial_turn as spatial
from tests.pipeline.orchestrator.test_m2_companion_recovery_turns import (  # noqa: F401
    _Choices,
    _companion_turn,
    faces,
    opened,
)
from tests.pipeline.orchestrator.test_m2_recovery_turns import _hero
from tests.pipeline.orchestrator.test_reroll_turn import _edge
from tests.pipeline.orchestrator.test_retaliation_turn import (  # noqa: F401
    _World,
    world,
)
from tests.pipeline.rpg.test_m2_hit_defense import candidate as defense_candidate
from tests.pipeline.rpg.test_rage import selected_index
from tests.services.dnd5e_state.builders import legal_character

OPEN_HAND = "classes.monk.warrior_of_the_open_hand"
#: What names the Bite: its entry, damage type and source's id (below).
SECRETS = ("bite", "piercing")


@pytest.fixture(scope="module")
def candidate() -> Any:  # overrides the recovery module's overlay
    """``opened``'s default index: the selected release itself."""
    return selected_index()


@pytest.fixture()
def rolled(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Overrides the Retaliation world's dice: the Bite's d20 15 (a hit), the
    redirect save's d20 2 (a failure), every other die 3."""
    seen: list[str] = []
    d20s = [15, 2]

    def roll(self: object, expression: str) -> DiceResult:
        seen.append(expression)
        count, _, rest = expression.partition("d")
        if rest.startswith("20"):
            face = d20s.pop(0) if d20s else 15
            return DiceResult(expression=expression, raw_rolls=(face,), chosen=face)
        raw = (3,) * int(count)
        return DiceResult(expression=expression, raw_rolls=raw, chosen=sum(raw))

    monkeypatch.setattr(SystemRandomDiceService, "roll", roll)
    return seen


@pytest.fixture()
def monk(monkeypatch: pytest.MonkeyPatch) -> None:
    """Listed before ``world``: its index and hero become the candidate's
    Monk 3 (counter ``classes.monk:focus_points`` 3, the builder's 7 HP)."""
    monkeypatch.setattr(turn, "typed_index", defense_candidate)
    monkeypatch.setattr(
        turn,
        "legal_character",
        lambda index, *_a, **_k: legal_character(
            index, "classes.monk", 3, subclass=OPEN_HAND
        ),
    )


def _focus(w: _World) -> int:
    state = w.adjudication.character().stored.state
    return next(
        c.expended
        for c in state.usage_counters or ()
        if c.counter_id == "classes.monk:focus_points"
    )


def _answer(w: _World, option: str) -> Any:
    sequences = w.sequences
    assert sequences is not None
    view = sequences.current(w.rig.story_id)
    assert view is not None and view.pending_decision is not None, view
    decision = view.pending_decision
    assert option in [o.option_id for o in decision.options], decision.options
    return decision, sequences.submit_decision(
        MechanicalDecisionSubmission(
            decision_request_id=decision.decision_request_id,
            expected_decision_revision=decision.decision_revision,
            option_id=option,
        )
    )


def _resume(w: _World, sequence_id: Any) -> Any:
    return w.rig.orch.orchestrate_rpg_resume(
        w.rig.story_id,
        w.rig.node_id,
        sequence_id,
        access_path=RuntimeAccessPath.HOSTED,
        sojourner_id=spatial.SOJOURNER,
    )


@pytest.mark.parametrize("visibility", ["shown", "hidden"])
def test_deflect_and_redirect_persist_across_the_resume(
    monk: None, world: _World, rolled: list[str], visibility: str  # noqa: F811
) -> None:
    before = world.hp()
    bite = turn._bite(world, visibility)  # noqa: SLF001
    bite["hit_defense"] = {
        "sees_attacker": True,
        "redirect_within": [turn._ref("creature", world.wolf)],  # noqa: SLF001
    }
    world.adjudication.rolls = [
        turn._edge("begin_turn", world.wolf),  # noqa: SLF001
        bite,
        turn._edge("end_turn", world.wolf),  # noqa: SLF001
    ]
    announce = world.rig.turn("The wolf lunges at me.")
    assert (
        announce.disposition is PipelineDisposition.DELIVERED
    ), announce.pipeline_error_summary
    assert rolled == ["1d20", "1d6"], rolled  # the Bite's dice, once
    assert world.hp() == before and _focus(world) == 0 and not world.spent()
    take, _ = _answer(world, f"take:{hit_defense.DEFLECT_ATTACKS}")
    redirect, ready = _answer(world, "redirect:0")
    resumed = _resume(world, ready.sequence_id)
    assert (
        resumed.disposition is PipelineDisposition.DELIVERED
    ), resumed.pipeline_error_summary
    # Never the Bite again: the reduction, the wolf's save, the redirect.
    assert rolled[2:] == ["1d10", "1d20", "2d6"], rolled
    # Read back from the store: the Bite fully deflected; Focus and the
    # Reaction spent once; the wolf takes two d6 (3 each) + Dexterity.
    dex = hit_defense._modifier(  # noqa: SLF001
        world.adjudication.character(), hit_defense.AbilityScore.DEXTERITY
    )
    assert world.hp() == before
    assert _focus(world) == 1 and world.spent()
    assert world.wolf_hp() == 40 - (6 + dex)
    again = _resume(world, ready.sequence_id)
    assert again.disposition is PipelineDisposition.PIPELINE_ERROR
    assert _focus(world) == 1 and world.hp() == before
    assert world.wolf_hp() == 40 - (6 + dex)
    if visibility == "hidden":
        told = json.dumps(
            [
                turn._views(announce),  # noqa: SLF001
                turn._views(resumed),  # noqa: SLF001
                take.model_dump(mode="json"),
                redirect.model_dump(mode="json"),
            ]
        ).lower()
        for secret in (*SECRETS, str(world.wolf)):
            assert secret not in told, secret
        assert not any(ch.isdigit() for ch in take.prompt), take.prompt


@pytest.fixture()
def tired_monk(monkeypatch: pytest.MonkeyPatch) -> None:
    """Listed before ``world``: the candidate's Monk 3 with 2 Focus Points
    expended and 3 of 20 Hit Points."""

    def build(index: Any, *_a: Any, **_k: Any) -> Any:
        state = legal_character(index, "classes.monk", 3, subclass=OPEN_HAND)
        counters = tuple(
            (
                c.model_copy(update={"expended": 2})
                if c.counter_id == "classes.monk:focus_points"
                else c
            )
            for c in state.usage_counters or ()
        )
        hp = HitPoints(current=3, maximum=20, temporary=0)
        return state.model_copy(update={"usage_counters": counters, "hit_points": hp})

    monkeypatch.setattr(turn, "typed_index", defense_candidate)
    monkeypatch.setattr(turn, "legal_character", build)


def test_uncanny_metabolism_is_asked_and_persists_across_the_resume(
    tired_monk: None, world: _World, rolled: list[str]  # noqa: F811
) -> None:
    from afterworlds.pipeline.rpg import metabolism

    world.adjudication.rolls = [
        {
            "check_label": "Initiative",
            "subsystem_tag": "check",
            "visibility": "shown",
            "operation": "initiative",
        }
    ]
    announce = world.rig.turn("I ready myself as the wolf circles.")
    assert (
        announce.disposition is PipelineDisposition.DELIVERED
    ), announce.pipeline_error_summary
    assert _focus(world) == 2 and world.hp() == 3  # nothing before the answer
    asked, ready = _answer(world, metabolism.TAKE)
    assert "Uncanny Metabolism" in asked.prompt
    resumed = _resume(world, ready.sequence_id)
    assert (
        resumed.disposition is PipelineDisposition.DELIVERED
    ), resumed.pipeline_error_summary
    # Read back: all Focus regained, 3 + the die's 3 + Monk level 3 Hit
    # Points, the use spent once; a replay changes nothing.
    assert _focus(world) == 0 and world.hp() == 3 + 3 + 3
    assert rolled == ["1d20", "1d6"], rolled
    state = world.adjudication.character().stored.state
    [limit] = [
        c for c in state.usage_counters or () if c.counter_id == metabolism.COUNTER
    ]
    assert limit.expended == 1
    assert _resume(world, ready.sequence_id).disposition is (
        PipelineDisposition.PIPELINE_ERROR
    )
    assert world.hp() == 9


_WIZARD = _hero("classes.wizard", 3, DieSize.D6, hp=20)


def test_a_companions_uncanny_dodge_is_the_gamemasters(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    index = selected_index()
    w = opened(_WIZARD, index)
    rogue = legal_character(index, "classes.rogue", 5, subclass="classes.rogue.thief")
    sheet = party._companion(  # noqa: SLF001
        w, rogue, hit_points=HitPoints(current=40, maximum=40, temporary=0)
    )
    hero_before = w.state()
    bite = {
        "check_label": "The wolf bites",
        "subsystem_tag": "attack",
        "visibility": "hidden",
        "operation": "creature_attack",
        "creature_attack": {
            "attacker": {"kind": "creature", "subject_id": str(w.wolf)},
            "entry": "Bite",
            "target": {"kind": "character", "subject_id": str(sheet)},
            "range": "within_reach",
            "cover": "none",
            "attacker_light": "bright",
            "target_light": "bright",
            "allies_within_5_feet_of_target": [],
        },
        "hit_defense": {"sees_attacker": True, "redirect_within": []},
    }
    gm = _Choices(
        [_edge("begin_turn", w.foe), bite, _edge("end_turn", w.foe)],
        f"take:{hit_defense.UNCANNY_DODGE}",
    )
    party._provide(w, gm)  # noqa: SLF001
    faces[:] = [19]
    result = w.rig.turn("The wolf leaps at Tamsin.")
    assert result.disposition is PipelineDisposition.DELIVERED, (
        result.pipeline_error_summary,
        w.adjudication.raised,
    )
    asked = gm.asked()
    assert len(asked) == 1 and "[Companion choice]" in asked[0]
    assert "damage" in asked[0]  # the GameMaster is told the amount, hidden or not
    assert w.sequences.current(w.rig.story_id) is None  # never the player's
    # The Bite's 3 + 2 = 5, halved (round down) to 2, on the companion's row.
    companion = party._sheet(w, sheet).state  # noqa: SLF001
    assert companion.hit_points.current == 40 - 2
    assert w.state() == hero_before
