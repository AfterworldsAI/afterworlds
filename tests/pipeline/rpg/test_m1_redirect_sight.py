"""CRD Issue 15d (#231 M1, PR #261 review): Redirect Attack's sight reading
on the Turn preflight's projected conditions.

Redirect Attack (``monsters-A-Z.md``:7487) answers an attack roll by "a
creature the goblin can see". The preflight checks a later operation with
every condition an earlier one could apply already present
(``with_possible``, ids in ``subject.speculative``). The trigger reads only
conditions the subject actually has (``hit_reactions._settled``, shared with
the Reaction capability check): a goblin that might be Blinded, or an
attacker that might be Invisible, can still see, so Redirect is held; a
recorded one cannot, so it is silent.

Reachability: on the projected view the route's sight rests on a projected
condition, so it is not handed to Redirect (``vision.target_sees``, PR #268)
and Redirect holds: an over-hold there, never a silent roll. The strongest ordinary
sequence, a Gibbering Mouther's Blinding Spittle (:7002) then its Bite at the
Goblin Boss, is two Actions with no Multiattack, and the Turn refuses it
before any die.
"""

from __future__ import annotations

import dataclasses
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import ConditionKind
from afterworlds.models.dnd5e_state import ConditionInstance
from afterworlds.pipeline.rpg import hit_reactions
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.services.dnd5e_state.turn import TurnCreature, with_possible
from tests.pipeline.rpg.test_creature_attacks import _bite
from tests.pipeline.rpg.test_weapon_attacks import _attacker, _creature, _proposal
from tests.rpg_characters import item

GOBLIN_BOSS = "monsters.goblins.goblin_boss"
MOUTHER = "monsters.gibbering_mouther.gibbering_mouther"
CLUB = dataclasses.replace(item("equipment.weapons.club"), equipped=True)
_CALL: dict[str, Any] = dict(
    ranged=False, damage_types=(), coordination=None, subjects=(), in_range=()
)


def _key(subject: Any) -> tuple[str, str]:
    kind = "creature" if isinstance(subject, TurnCreature) else "character"
    return kind, str(subject.subject_id)


def _recorded(subject: Any, condition: ConditionKind) -> Any:
    instance = ConditionInstance(
        instance_id=f"m1-rs-{condition.value}",
        condition=condition,
        visibility="visible",  # type: ignore[arg-type]
    )
    state = subject.stored.state.model_copy(
        update={"conditions": (*(subject.stored.state.conditions or ()), instance)}
    )
    return dataclasses.replace(
        subject, stored=dataclasses.replace(subject.stored, state=state)
    )


def _projected(wizard: Any, goblin: TurnCreature, condition: ConditionKind) -> Any:
    """The preflight's view: *condition* possible on the goblin (Blinded) or
    the attacking wizard (Invisible), as ``with_possible`` builds it."""
    who = goblin if condition is ConditionKind.BLINDED else wizard
    view, subjects = with_possible(
        wizard, {_key(goblin): goblin}, {_key(who): {condition}}
    )
    return view, subjects[_key(goblin)]


def _redirect_held(target: Any, attacker: Any) -> bool:
    try:
        hit_reactions.refuse(target, attacker, **_CALL)
    except AdjudicationRefusal as refusal:
        assert refusal.kind is RefusalKind.UNSUPPORTED_CAPABILITY
        assert "Redirect Attack" in refusal.detail
        return True
    return False


@pytest.mark.parametrize("condition", [ConditionKind.BLINDED, ConditionKind.INVISIBLE])
def test_a_projected_sight_condition_keeps_redirect_attack_held(
    condition: ConditionKind,
) -> None:
    """Possible only: the goblin may still see the attacker, so Redirect is
    held. The projection is really present on the view."""
    wizard, goblin = _projected(_attacker(CLUB), _creature(GOBLIN_BOSS, 300), condition)
    who = goblin if condition is ConditionKind.BLINDED else wizard
    assert who.speculative
    assert any(c.condition is condition for c in who.stored.state.conditions)
    assert _redirect_held(goblin, wizard)


@pytest.mark.parametrize("condition", [ConditionKind.BLINDED, ConditionKind.INVISIBLE])
def test_a_recorded_sight_condition_still_rules_redirect_attack_out(
    condition: ConditionKind,
) -> None:
    """Established: a recorded Blinded goblin or Invisible attacker (the
    Goblin Boss sees by Darkvision only, :7463) cannot see, so it is silent;
    with neither, Redirect is held."""
    wizard, goblin = _attacker(CLUB), _creature(GOBLIN_BOSS, 300)
    assert _redirect_held(goblin, wizard)
    if condition is ConditionKind.BLINDED:
        goblin = _recorded(goblin, condition)
    else:
        wizard = _recorded(wizard, condition)
    assert not _redirect_held(goblin, wizard)


@pytest.mark.parametrize("condition", [ConditionKind.BLINDED, ConditionKind.INVISIBLE])
def test_the_routes_sight_rule_refuses_the_projected_view_first(
    condition: ConditionKind,
) -> None:
    """On the same projected view the preflight never rolls silently. With
    C29 the route computes the goblin's sight instead of refusing for it, and
    that sight rests on a condition only projected (``speculative``), so the
    attack's sight is not handed to Redirect (:func:`.vision.target_sees`):
    Redirect reads the settled conditions and holds, before any die."""
    wizard, goblin = _projected(_attacker(CLUB), _creature(GOBLIN_BOSS, 300), condition)
    with pytest.raises(AdjudicationRefusal) as caught:
        D20RulesSystemAdapter().require_supported(
            _proposal(goblin, CLUB), wizard, {_key(goblin): goblin}
        )
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert "Redirect Attack" in caught.value.detail


def test_spittle_then_bite_at_the_goblin_boss_rolls_no_die() -> None:
    """The strongest ordinary sequence: on the Mouther's own turn, Blinding
    Spittle (a save, Recharge 5-6) at the Goblin Boss, then its Bite at it.
    Two Actions and no Multiattack: the delivered Turn refuses before any
    die."""
    from afterworlds.models.dnd5e_state import (
        ActiveTurn,
        SubjectReference,
        TurnCoordination,
    )
    from afterworlds.models.enums import DiceHandling, RollVisibility
    from afterworlds.models.rpg import CreatureSaveEffectSelection, RollProposal
    from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
    from afterworlds.services.dnd5e_state.coordination import StoredCoordination
    from tests.pipeline.rpg.test_adjudication_service import (
        _STORY_ID,
        _TURN_ID,
        _FakeProvider,
        _make_assembled,
        _make_session,
    )
    from tests.pipeline.rpg.test_creature_attacks import _ref
    from tests.pipeline.rpg.test_weapon_attacks import _dice

    mouther = _creature(MOUTHER, 67)
    mouther = dataclasses.replace(
        mouther,
        stored=dataclasses.replace(
            mouther.stored,
            state=mouther.stored.state.model_copy(update={"usage_counters": ()}),
        ),
    )
    goblin, wizard = _creature(GOBLIN_BOSS, 300), _attacker()
    spittle = RollProposal(
        check_label="Blinding Spittle",
        subsystem_tag="save_effect",
        visibility=RollVisibility.SHOWN,
        operation="creature_save_effect",
        creature_save_effect=CreatureSaveEffectSelection(
            source=_ref(mouther), entry="Blinding Spittle", targets=(_ref(goblin),)
        ),
    )
    bite = _bite(mouther, goblin, target_within_5_feet=True)
    me = SubjectReference(kind="creature", subject_id=mouther.subject_id)
    document = TurnCoordination(
        active=ActiveTurn(subject=me, instance=1), next_instance=2
    )
    read = {str(s.subject_id): s for s in (mouther, goblin)}
    dice = _dice((15,), (1,))
    with pytest.raises(AdjudicationRefusal) as caught:
        RpgAdjudicationPassService(
            adapter=D20RulesSystemAdapter(),
            subject_loader=lambda _story, ref: read[str(ref.subject_id)],
            coordination_loader=lambda _story: StoredCoordination(
                _STORY_ID, 1, document
            ),
            bounded_loader=lambda _story, _ref: [],
            aura_loader=lambda _story: [],
        ).adjudicate(
            _make_assembled(),
            _make_session(DiceHandling.AI_ROLLS),
            wizard,
            dice,
            provider=_FakeProvider(
                [p.model_dump(mode="json", exclude_none=True) for p in (spittle, bite)]
            ),
            story_id=_STORY_ID,
            originating_turn_id=_TURN_ID,
        )
    assert dice.calls == []
    # The action economy, not sight or Redirect, is what holds it.
    assert caught.value.kind is RefusalKind.INVALID_SELECTION
    assert caught.value.detail == "glossary.action/action was already used this turn"
