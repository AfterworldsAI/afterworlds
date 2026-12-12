"""CRD Issue 15d (#231): the player's Rage extension election on real
normal Turns, through the orchestrator and the action-resolution sequence.

DIAGNOSTIC ONLY, NOT CREDITED PROOF: the character is bound to the selected
C18 binding, whose authority reads answer, in memory, with
:func:`~tests.pipeline.rpg.test_rage_combat.c19_variant` (C18 plus C19's
pending Rage benefit and Unarmored Defense facts). Final proof waits for the
published C19 store.

A Barbarian 3 enters Rage: the entry Turn pauses for the election before
anything else, the Sojourner answers, and the resumed Turn spends one Rage
and one Bonus Action. On its next turn a hidden attack extends the Rage as
elected. On the turn after, the player revokes the election (``rage:
elect``) before a hidden attack in the same Turn, which then leaves the
Rage unextended. No die is redrawn on resume or delivery.
"""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy.orm import Session

from afterworlds.models.dnd5e_state import ActiveEffect
from afterworlds.models.enums import DiceHandling, RpgInteractionPhase
from afterworlds.models.rpg import MechanicalDecisionSubmission
from afterworlds.pipeline.orchestrator.models import PipelineDisposition
from afterworlds.services.dnd5e_state import coordination, holdings, service, store
from afterworlds.services.dnd5e_state import turn as turn_module
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from tests.ingestion.mechanical.sequence_stack import (
    Stack,
    Story_,
    scripted_dice,
    stack,
)
from tests.ingestion.mechanical.test_action_resolution_on_published_release import (
    begin,
)
from tests.ingestion.mechanical.test_bounded_d20_on_published_release import (
    g1_store,
    gm,
)
from tests.pipeline.rpg.test_rage_combat import c19_variant
from tests.services.dnd5e_state.builders import legal_character, real_index

__all__ = ["g1_store", "gm", "stack"]  # fixtures used by pytest

GM = list[list[dict[str, Any]]]
RAGE = "classes.barbarian.rage"
BONUS = "play.actions/one_bonus_action"


def _bind_c19(monkeypatch: pytest.MonkeyPatch) -> AuthorityIndex:
    """Authority reads of the C19 variant's binding answer with it."""
    index = c19_variant()
    real_index_of = service.authority_index

    def index_of(session: Session, binding: Any, **kw: Any) -> Any:
        if binding == index.binding:
            return index
        return real_index_of(session, binding, **kw)

    def current(session: Session, binding: Any, **kw: Any) -> None:
        del session, kw
        assert binding == index.binding

    for module in (service, turn_module, holdings):
        monkeypatch.setattr(module, "authority_index", index_of)
    for module in (service, holdings):
        monkeypatch.setattr(module, "require_current", current)
    return index


def _barbarian_story(stack: Stack, index: AuthorityIndex) -> tuple[Story_, UUID]:
    base = legal_character(real_index(), "classes.barbarian", 3)
    assert base.ability_scores is not None
    sheet = base.model_copy(
        update={
            "ability_scores": base.ability_scores.model_copy(update={"strength": 16})
        }
    )
    story = stack.story(DiceHandling.AI_ROLLS, character=sheet, binding=index.binding)
    wolf = stack.creature(story, hp=60, binding=index.binding)
    return story, wolf


def _end(story: Story_) -> dict[str, Any]:
    return {**begin(story), "operation": "end_turn"}


def _rage(mode: str) -> dict[str, Any]:
    return {
        "check_label": "Rage",
        "subsystem_tag": "rage",
        "visibility": "shown",
        "operation": "rage",
        "rage": mode,
    }


def _hidden_throw(stack: Stack, story: Story_, wolf: UUID) -> dict[str, Any]:
    """A hidden Strength Handaxe throw at the wolf, the GameMaster naming it
    an enemy. Thrown, not melee: a hidden melee attack is refused, since its
    knockout decision would reveal the hit."""
    axe = stack.item(story, "equipment.weapons.handaxe", equipped=True)
    return {
        "check_label": "Handaxe throw",
        "subsystem_tag": "attack",
        "visibility": "hidden",
        "operation": "weapon_attack",
        "weapon_attack": {
            "weapon_item_id": str(axe),
            "target": {"kind": "creature", "subject_id": str(wolf)},
            "range": "within_normal_range",
            "cover": "none",
            "attacker_light": "bright",
            "target_light": "bright",
            "thrown": True,
            "hostiles_within_5_feet": [],
            "hands": {"held": [{"item_id": str(axe), "hands": 1}], "free_hands": 1},
            "target_is_enemy": True,
        },
    }


def _standing(stack: Stack, story: Story_) -> ActiveEffect:
    with stack.factory() as s:
        stored = store.get_character(s, story.sheet_id)
    assert stored is not None
    (effect,) = [
        e for e in stored.state.active_effects or () if e.source.record_key == RAGE
    ]
    return effect


def _expended(stack: Stack, story: Story_) -> int:
    with stack.factory() as s:
        stored = store.get_character(s, story.sheet_id)
    assert stored is not None
    (counter,) = [
        c for c in stored.state.usage_counters or () if c.entitlement_key == "rages"
    ]
    return int(counter.expended)


def _document(stack: Stack, story: Story_) -> Any:
    with stack.factory() as s:
        return coordination.read(s, story.story_id).document


def _answer(stack: Stack, story: Story_, option: str) -> Any:
    view = stack.sequences.current(story.story_id)
    assert view is not None and view.pending_decision is not None
    assert view.pending_roll is None
    decision = view.pending_decision
    assert view.interaction_phase is RpgInteractionPhase.PENDING_MECHANICAL_DECISION
    stack.sequences.submit_decision(
        MechanicalDecisionSubmission(
            decision_request_id=decision.decision_request_id,
            expected_decision_revision=decision.decision_revision,
            option_id=option,
        )
    )
    result = stack.resume(story)
    assert result.disposition is PipelineDisposition.DELIVERED, result
    return decision


def _attack_audits(stack: Stack, story: Story_) -> list[dict[str, Any]]:
    return [
        p
        for row in stack.audit(story)
        if (p := json.loads(row.modifiers_json)).get("operation") == "weapon_attack"
    ]


def test_the_election_is_asked_on_entry_applied_hidden_and_revoked_before_attacking(
    stack: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    index = _bind_c19(monkeypatch)
    rolled = scripted_dice(
        monkeypatch, lambda e: (15,) if "d20" in e else (3,) * int(e.split("d")[0])
    )
    story, wolf = _barbarian_story(stack, index)
    before = _expended(stack, story)

    # Turn 1: entry pauses for the election before anything else.
    gm.append([begin(story), _rage("enter")])
    announce = stack.turn(story, "I fly into a rage.")
    assert announce.disposition is PipelineDisposition.DELIVERED, announce
    assert rolled == []
    asked = _answer(stack, story, "extend_rage")
    assert [o.option_id for o in asked.options] == [
        "extend_rage",
        "extend_rage_if_save",
        "keep_rage",
    ]
    assert "enemy" not in asked.model_dump_json().lower()
    entered = _standing(stack, story)
    assert {s.value for s in entered.selections or ()} == {
        "attack_roll_against_enemy",
        "force_enemy_saving_throw",
    }
    assert _expended(stack, story) == before + 1  # once, through the replay
    entry_turn = _document(stack, story).active.instance
    bonus = [u for u in _document(stack, story).uses if u.key == BONUS]
    assert [u.instance for u in bonus] == [entry_turn]
    assert entered.ends is not None and entered.ends.turn is not None
    assert entered.ends.turn.created_in_turn == entry_turn
    assert rolled == []

    # Turn 2: the next turn's hidden attack extends it, asking nothing.
    gm.append([_end(story), begin(story), _hidden_throw(stack, story, wolf)])
    second = stack.turn(story, "I hurl my handaxe at the wolf.")
    assert second.disposition is PipelineDisposition.DELIVERED, second
    assert stack.sequences.current(story.story_id) is None or (
        stack.sequences.current(story.story_id).pending_decision is None  # type: ignore[union-attr]
    )
    next_turn = _document(stack, story).active.instance
    extended = _standing(stack, story)
    assert extended.instance_id == entered.instance_id
    assert extended.ends is not None and extended.ends.turn is not None
    assert extended.ends.turn.created_in_turn == next_turn
    (hit,) = _attack_audits(stack, story)
    assert hit["rage"]["extended"] is True
    assert hit["rage"]["intent"] == "extend_rage"
    assert not [u for u in _document(stack, story).uses if u.key == BONUS]
    drawn = list(rolled)

    # Turn 3: revoked before the hidden attack in the same Turn.
    gm.append(
        [
            _end(story),
            begin(story),
            _rage("elect"),
            _hidden_throw(stack, story, wolf),
        ]
    )
    third = stack.turn(story, "No more fury-chasing; I throw another axe.")
    assert third.disposition is PipelineDisposition.DELIVERED, third
    assert rolled == drawn  # the question comes before the attack's dice
    revoked = _answer(stack, story, "keep_rage")
    assert "secret" in revoked.prompt
    kept = _standing(stack, story)
    assert kept.instance_id == entered.instance_id
    assert kept.selections == ()
    assert kept.ends == extended.ends  # not extended
    last = _attack_audits(stack, story)[-1]
    assert last["rage"]["extended"] is False
    assert last["rage"]["intent"] == "keep_rage"
    assert not [u for u in _document(stack, story).uses if u.key == BONUS]
    assert _expended(stack, story) == before + 1
    # The attack's dice were drawn once, after the answer; nothing redrawn.
    assert len(rolled) == len(drawn) + 2
