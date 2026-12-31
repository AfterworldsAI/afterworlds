"""CRD Issue 15d (#231) M2 P1-04: Grapple and Shove through the live
``weapon_attack`` route (:mod:`.grapple_ops`): proposal, cost, the target's
own save choice, effect and push.

On C27 the options are untyped: the proposal keeps the attack path's
refusal, and on the native C28 preview it refuses until the adapter is
recertified. :func:`recertified` stands in for that recertification (the
manifest owner's), so the open cases run as the C28 adapter would.
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import ConditionKind
from afterworlds.models.dnd5e_state import TurnCoordination
from afterworlds.models.rpg import DiceResult, HandFacts, RollProposal, SubjectRef
from afterworlds.pipeline.rpg import (
    capability,
    economy,
    grapple,
    grapple_moves,
    grapple_ops,
)
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.services.dnd5e_state.effects import apply_effects
from tests.pipeline.rpg import test_weapon_attacks as attacks_t
from tests.pipeline.rpg.test_grapple import (
    HANDS,
    _character,
    _dice,
    _grappled,
    _on,
    _ref_of,
    c28,
    untyped,
)
from tests.services.dnd5e_state.builders import real_index


@pytest.fixture
def recertified(monkeypatch: pytest.MonkeyPatch) -> None:
    """Certify a test's index as the recorded release does. C28 is recorded
    and the adapter certifies it natively, so on the recorded release this
    changes nothing; it still certifies an in-memory variant (a stripped
    control, another lane's pending facts) as if recertified. About twenty
    files in several lanes import it: kept, not removed."""
    original = capability.governing_fingerprint
    monkeypatch.setattr(
        capability,
        "governing_fingerprint",
        lambda _index, operation: original(real_index(), operation),
    )
    monkeypatch.setattr(
        capability,
        "GRAPPLE_FINGERPRINT",
        capability._fingerprint(c28(), capability.GRAPPLE_RULES),  # noqa: SLF001
    )


def wolf() -> Any:
    return _on(attacks_t._creature(), c28())


def _proposal(target: Any, option: str = grapple.GRAPPLE, **facts: Any) -> Any:
    kind = "character" if hasattr(target, "zero_hit_point_treatment") else "creature"
    selection: dict[str, Any] = {
        "weapon_item_id": None,
        "unarmed_strike": option,
        "target": SubjectRef(kind=kind, subject_id=target.subject_id),
        "range": "within_reach",
        "cover": "none",
        "attacker_light": "bright",
        "target_light": "bright",
        "hands": HANDS,
        "save_ability": "strength",
        **facts,
    }
    return RollProposal.model_validate(
        {
            "check_label": "Unarmed Strike",
            "subsystem_tag": "combat",
            "visibility": "shown",
            "operation": "weapon_attack",
            "weapon_attack": selection,
        }
    )


def _subjects(*others: Any) -> dict[tuple[str, str], Any]:
    return {(_ref_of(o).kind, str(o.subject_id)): o for o in others}


def _resolve(actor: Any, proposal: Any, *others: Any, dice: Any = None) -> Any:
    return D20RulesSystemAdapter().resolve_roll(
        proposal,
        actor,
        None,
        dice or _dice(1),
        gm_cheating=False,
        subjects=_subjects(*others),
    )


def _refused(kind: RefusalKind, actor: Any, proposal: Any, *others: Any) -> Any:
    dice = _dice(1)
    with pytest.raises(AdjudicationRefusal) as caught:
        _resolve(actor, proposal, *others, dice=dice)
    dice.roll.assert_not_called()
    assert caught.value.kind is kind, caught.value
    return caught.value


class Asking:
    """A sequence's dice: rolls *face* and answers each decision."""

    def __init__(self, face: int, answer: str) -> None:
        self.face, self.answer = face, answer
        self.asked: list[Any] = []
        self.rolled: list[str] = []

    def roll(self, expression: str) -> DiceResult:
        self.rolled.append(expression)
        return DiceResult(
            expression=expression, raw_rolls=(self.face,), chosen=self.face
        )

    def decide(self, request: Any) -> str:
        self.asked.append(request)
        return self.answer


def test_untyped_the_route_stays_closed_and_the_attack_path_refuses() -> None:
    """The no-fallback control (as C27 held it): rows untyped."""
    actor = _on(attacks_t._attacker(), untyped())
    target = _on(attacks_t._creature(), untyped())
    assert not grapple_ops.live(_proposal(target), actor.index)
    refusal = _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY, actor, _proposal(target), target
    )
    assert "not executed here" in refusal.detail


def test_grapple_rows_unlike_the_certified_pin_refuse_before_any_die() -> None:
    """No premature execution: a release whose grapple rows differ from the
    recorded C28 pin (here One Grapple per Hand untyped, the option still
    typed) refuses at certification, with no fixture."""
    changed = untyped((grapple.GRAPPLING, grapple.ONE_GRAPPLE_PER_HAND))
    actor = _on(_character(), changed)
    target = _on(wolf(), changed)
    assert grapple_ops.live(_proposal(target), actor.index)
    _refused(RefusalKind.INCOMPATIBLE_CERTIFICATION, actor, _proposal(target), target)


@pytest.mark.usefixtures("recertified")
def test_a_grapple_records_the_stated_save_and_persists_grappled() -> None:
    actor, target = _character(), wolf()
    record = _resolve(actor, _proposal(target), target)
    assert (record.outcome, record.dc, record.expression) == ("success", 9, "1d20")
    provenance = json.loads(record.modifiers_json)
    assert provenance["result"] == "grappled"
    assert (provenance["save"]["ability"], provenance["save_chosen_by"]) == (
        "strength",
        "gamemaster",
    )
    assert provenance["certificate"]["operation"] == "weapon_attack"
    assert provenance["grapple_rules"]["rules"] == "grapple"
    (effect,) = record.sheet_effects
    (held,) = apply_effects(target.stored.state, (effect,)).conditions or ()
    assert held.condition is ConditionKind.GRAPPLED
    assert (held.referent, held.escape_dc) == (_ref_of(actor), 9)
    resisted = _resolve(
        actor, _proposal(target, save_ability="dexterity"), target, dice=_dice(20)
    )
    assert (resisted.outcome, tuple(resisted.sheet_effects)) == ("failure", ())


@pytest.mark.usefixtures("recertified")
def test_the_heros_save_is_asked_once_never_stated() -> None:
    """rules-glossary.md:1499 "it chooses which": the Sojourner, for their
    character; the GameMaster's statement for it is refused."""
    companion, hero = _character(), _character()
    _refused(RefusalKind.INVALID_SELECTION, companion, _proposal(hero), hero)
    dice = Asking(1, "dexterity")
    record = _resolve(companion, _proposal(hero, save_ability=None), hero, dice=dice)
    (asked,) = dice.asked
    assert asked.decider == ("character", str(hero.subject_id))
    assert [o.option_id for o in asked.options] == ["strength", "dexterity"]
    assert dice.rolled == ["1d20"]
    provenance = json.loads(record.modifiers_json)
    assert (provenance["save"]["ability"], provenance["save_chosen_by"]) == (
        "dexterity",
        "sojourner",
    )
    # A direct call has no decision source: nothing is chosen for them.
    _refused(
        RefusalKind.MISSING_STATE, companion, _proposal(hero, save_ability=None), hero
    )


@pytest.mark.usefixtures("recertified")
def test_a_shove_prones_or_pushes_and_a_push_out_of_reach_ends_its_grapple() -> None:
    actor = _character()
    target = wolf()
    prone = _resolve(
        actor, _proposal(target, grapple.SHOVE, shove_outcome="prone"), target
    )
    (effect,) = prone.sheet_effects
    assert json.loads(effect.value_json)["condition"] == "prone"
    push = _proposal(target, grapple.SHOVE, shove_outcome="push", push_ft=5)
    pushed = json.loads(_resolve(actor, push, target).modifiers_json)
    assert (pushed["result"], pushed["feet"], pushed["ended_by_push"]) == (
        "pushed",
        5,
        [],
    )
    _refused(
        RefusalKind.INVALID_SELECTION,
        actor,
        _proposal(target, grapple.SHOVE, shove_outcome="push"),
        target,
    )
    # Its own grapple: pushed 5 feet past a 5-foot reach, it ends.
    held = _with_conditions(target, _grappled((actor,)))
    one_hand = HandFacts(held=(), free_hands=1)  # the other grapples
    own = _proposal(
        target, grapple.SHOVE, shove_outcome="push", push_ft=5, hands=one_hand
    )
    record = _resolve(actor, own, held)
    assert [e.operation for e in record.sheet_effects] == ["clear_condition"]
    # Another grappler's is the Turn's (grapple_moves): without the map,
    # whether the push breaks it is not established, refused before any die.
    other = wolf()
    touched = _with_conditions(target, _grappled((other,)))
    with pytest.raises(AdjudicationRefusal) as caught:
        grapple_moves.plan_pushes(
            [push],
            0,
            {0: _ref_of(actor)},
            None,
            {},
            None,
            everyone={
                (k.kind, str(k.subject_id)): s
                for s in (actor, touched, other)
                for k in (_ref_of(s),)
            },
        )
    assert caught.value.kind is RefusalKind.MISSING_STATE
    assert "without the map" in caught.value.detail


def _with_conditions(subject: Any, conditions: list[Any]) -> Any:
    state = subject.stored.state.model_copy(update={"conditions": tuple(conditions)})
    return dataclasses.replace(
        subject, stored=dataclasses.replace(subject.stored, state=state)
    )


@pytest.mark.usefixtures("recertified")
@pytest.mark.parametrize(
    ("facts", "kind"),
    [
        ({"save_ability": None}, RefusalKind.MISSING_STATE),
        ({"mastery": True}, RefusalKind.INVALID_SELECTION),
        ({"range": "within_normal_range"}, RefusalKind.INVALID_SELECTION),
        ({"ability": "wisdom"}, RefusalKind.INVALID_SELECTION),
    ],
)
def test_an_unestablished_or_impossible_grapple_refuses_before_any_die(
    facts: dict[str, Any], kind: RefusalKind
) -> None:
    target = wolf()
    _refused(kind, _character(), _proposal(target, **facts), target)


@pytest.mark.usefixtures("recertified")
def test_a_monk_uses_dexterity_while_martial_arts_applies(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Martial Arts' gate is recorded (C28): the sheet's gate decides and the
    DC uses Dexterity; the gate not met, or no Monk, refuses."""
    monk, target = _character("classes.monk"), wolf()
    dexterous = _proposal(target, ability="dexterity")
    assert grapple_ops.martial.martial_arts_typed(monk.index)
    record = _resolve(monk, dexterous, target)
    assert record.dc == 12
    monkeypatch.setattr(grapple_ops.attacks, "martial_arts_for", lambda *_a: None)
    _refused(RefusalKind.INVALID_SELECTION, monk, dexterous, target)
    _refused(
        RefusalKind.INVALID_SELECTION,
        _character(),
        _proposal(target, ability="dexterity"),
        target,
    )


@pytest.mark.usefixtures("recertified")
def test_a_grappling_hand_is_not_free() -> None:
    actor = _character()
    target, held = wolf(), _with_conditions(wolf(), _grappled((actor,)))
    _refused(RefusalKind.INVALID_SELECTION, actor, _proposal(target), target, held)
    one_free = HandFacts(held=(), free_hands=1)
    prone = _proposal(target, grapple.SHOVE, shove_outcome="prone", hands=one_free)
    assert _resolve(actor, prone, target, held).outcome == "success"


@pytest.mark.usefixtures("recertified")
def test_it_costs_one_of_the_attack_actions_attacks_and_could_grapple() -> None:
    actor, target = _character(), wolf()
    proposal = _proposal(target)
    uses = economy.costs(proposal, actor, _subjects(target), TurnCoordination())
    assert [u.key for u in uses][-1] == (
        "glossary.attack/attack_roll#1:glossary.unarmed_strike:None"
    )
    assert D20RulesSystemAdapter().possible_conditions(
        proposal, actor, _subjects(target)
    ) == {("creature", str(target.subject_id)): frozenset({ConditionKind.GRAPPLED})}
