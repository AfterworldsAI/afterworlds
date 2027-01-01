"""The martial lane — CRD Issue 15d (#231) M2: P1-01 Extra Attack, P1-02
Sneak Attack, P1-06 Action Surge and Improved Critical.

Every positive case runs on the selected release (C28) as recorded and
certified: nothing injected. The negative cases strip the lane's rows from it
explicitly (:func:`tests.pipeline.rpg.c28_martial.untyped`): none is then
typed, and each refuses by name before any die (the M1 holds, unchanged).
Nothing here is acceptance.
"""

from __future__ import annotations

import contextlib
import dataclasses
import json
from collections.abc import Iterator
from typing import Any
from unittest.mock import MagicMock

import pytest

from afterworlds.models.dnd5e_state import (
    ActiveTurn,
    SubjectReference,
    TurnCoordination,
    TurnUse,
)
from afterworlds.models.enums import DiceHandling, RollVisibility
from afterworlds.models.rpg import DiceResult, RollProposal
from afterworlds.pipeline.rpg import attacks, economy, martial
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.services.dnd5e_state import coordination, validation
from afterworlds.services.dnd5e_state.coordination import (
    EdgeRefused,
    StoredCoordination,
)
from afterworlds.services.dnd5e_state.turn import TurnCharacter, TurnCreature
from tests.pipeline.rpg import c28_martial
from tests.pipeline.rpg.test_ac1_contributor_comparison import _character, _creature
from tests.pipeline.rpg.test_adjudication_service import (
    _STORY_ID,
    _TURN_ID,
    _FakeProvider,
    _make_assembled,
    _make_session,
)
from tests.pipeline.rpg.test_rage import selected_index
from tests.pipeline.rpg.test_weapon_attacks import _proposal

SURGE_OP = "action_surge"


@pytest.fixture(scope="module")
def selected() -> Any:
    return selected_index()


@pytest.fixture(scope="module")
def untyped() -> Any:
    """Explicit mutation: the selected release with every row this lane
    consumes (:data:`c28_martial.MARTIAL`) typing nothing."""
    return c28_martial.untyped(selected_index(), *c28_martial.MARTIAL)


class Script:
    """Faces in order (d20 first, then each damage term), decisions in order;
    records each expression and question."""

    def __init__(self, faces: list[int], answers: list[str] | None = None) -> None:
        self.faces, self.answers = list(faces), list(answers or [])
        self.calls: list[str] = []
        self.asked: list[Any] = []

    def roll(self, expression: str) -> DiceResult:
        self.calls.append(expression)
        count = int(expression.split("d")[0] or 1)
        if "kh" in expression or "kl" in expression:
            count = 2
        drawn = tuple(self.faces.pop(0) for _ in range(count))
        if "kh" in expression:
            chosen = max(drawn)
        elif "kl" in expression:
            chosen = min(drawn)
        else:
            chosen = drawn[0] if "d20" in expression else sum(drawn)
        return DiceResult(expression=expression, raw_rolls=drawn, chosen=chosen)

    def decide(self, described: Any) -> str | None:
        self.asked.append(described)
        return self.answers.pop(0) if self.answers else None


def _on(character: TurnCharacter, index: Any) -> TurnCharacter:
    return dataclasses.replace(character, index=index)


def _fighter(level: int, index: Any, **spec: Any) -> TurnCharacter:
    sub = "classes.fighter.champion" if level >= 3 else None
    return _on(
        _character(
            {
                "cls": "classes.fighter",
                "level": level,
                "species": "human",
                "sub": sub,
                "items": ["equipment.weapons.club"],
                **spec,
            }
        ),
        index,
    )


def _rogue(index: Any, *, weapon: str = "dagger", **spec: Any) -> TurnCharacter:
    return _on(
        _character(
            {
                "cls": "classes.rogue",
                "level": 3,
                "sub": "classes.rogue.thief",
                "species": "human",
                "items": [f"equipment.weapons.{weapon}"],
                **spec,
            }
        ),
        index,
    )


def _wolf(**spec: Any) -> TurnCreature:
    return _creature({"creature": "animals.wolf", "hp": 60, **spec})


def _swing(attacker: TurnCharacter, target: Any, **facts: Any) -> RollProposal:
    return _proposal(target, attacker.items[0], **facts)


def _turn(actor: Any, uses: tuple[TurnUse, ...] = ()) -> TurnCoordination:
    kind = "creature" if isinstance(actor, TurnCreature) else "character"
    return TurnCoordination(
        active=ActiveTurn(
            subject=SubjectReference(kind=kind, subject_id=actor.subject_id),
            instance=1,
        ),
        next_instance=2,
        uses=uses,
    )


def _resolve(
    attacker: TurnCharacter,
    target: Any,
    proposal: RollProposal,
    dice: Any,
    document: TurnCoordination | None = None,
) -> Any:
    return D20RulesSystemAdapter().resolve_roll(
        proposal,
        attacker,
        None,
        dice,
        gm_cheating=False,
        subjects={attacks.subject_key(target): target},
        coordination=document if document is not None else _turn(attacker),
    )


def _service(
    actor: TurnCharacter,
    creatures: list[TurnCreature],
    *proposals: RollProposal,
    document: TurnCoordination | None = None,
) -> Any:
    from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService

    by_id = {str(c.subject_id): c for c in creatures}
    dice = MagicMock()

    def roll(expression: str) -> DiceResult:
        face = 15 if "d20" in expression else 3
        count = int(expression.split("d")[0] or 1) if "d20" not in expression else 1
        return DiceResult(
            expression=expression, raw_rolls=(face,) * count, chosen=face * count
        )

    dice.roll.side_effect = roll
    # An earlier delivery's turn record, or a fresh turn of the actor's.
    turn = document if document is not None else _turn(actor)
    return RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        subject_loader=lambda _story, ref: by_id[str(ref.subject_id)],
        coordination_loader=lambda _story: StoredCoordination(_STORY_ID, 1, turn),
        bounded_loader=lambda _story, _ref: [],
    ).adjudicate(
        _make_assembled(),
        _make_session(DiceHandling.AI_ROLLS),
        actor,
        dice,
        provider=_FakeProvider([_tool_input(p) for p in proposals]),
        story_id=_STORY_ID,
        originating_turn_id=_TURN_ID,
    )


def _tool_input(proposal: RollProposal) -> dict[str, Any]:
    """The proposal as the GameMaster's tool sends it: unset fields left out,
    but an Unarmed Strike's required null weapon kept."""
    out = proposal.model_dump(mode="json", exclude_none=True)
    if "weapon_attack" in out:
        out["weapon_attack"].setdefault("weapon_item_id", None)
    return out


def _surge() -> RollProposal:
    return RollProposal(
        check_label="Action Surge",
        subsystem_tag="feature",
        visibility=RollVisibility.SHOWN,
        operation=SURGE_OP,
    )


def _refusal(call: Any) -> AdjudicationRefusal:
    with pytest.raises(AdjudicationRefusal) as caught:
        call()
    return caught.value


def _keys(record: Any) -> list[str]:
    return [u.key for u in record.turn_uses]


def _roll_key(n: int, attacker: TurnCharacter) -> str:
    item = attacker.items[0]
    return f"glossary.attack/attack_roll#{n}:{item.record_key}:{item.item_id}"


# ---------------------------------------------------------------------------
# The rows this lane consumes
# ---------------------------------------------------------------------------


def test_the_selected_release_types_each_consumed_row(selected: Any) -> None:
    for where in (*c28_martial.MARTIAL, *c28_martial.RIDERS):
        component = selected.component(*where)
        assert component is not None and component.facts, where


def test_untyped_none_of_them_is_read(untyped: Any) -> None:
    index = untyped
    state = _fighter(5, index).stored.state
    assert martial.attack_allowance(index, state).untyped == (
        "classes.fighter.extra_attack"
    )
    assert martial.surge(index, state) is None
    assert not martial.improved_critical_typed(index)
    assert martial.sneak_attack(index, _rogue(index).stored.state) is None


# ---------------------------------------------------------------------------
# Extra Attack (P1-01)
# ---------------------------------------------------------------------------


def test_extra_attack_gives_a_fighter_5_two_rolls_in_one_attack_action(
    selected: Any,
) -> None:
    fighter, wolf = _fighter(5, selected), _wolf()
    result = _service(fighter, [wolf], _swing(fighter, wolf), _swing(fighter, wolf))
    first, second = result.proposals
    assert _keys(first) == [economy.ACTION, _roll_key(1, fighter)]
    assert _keys(second) == [_roll_key(2, fighter)]  # no second action
    assert second.total is not None


def test_a_third_roll_in_one_attack_action_refuses_before_any_die(
    selected: Any,
) -> None:
    fighter, wolf = _fighter(5, selected), _wolf()
    refused = _refusal(lambda: _service(fighter, [wolf], *[_swing(fighter, wolf)] * 3))
    assert refused.kind is RefusalKind.INVALID_SELECTION
    assert "classes.fighter.extra_attack" in refused.detail


@pytest.mark.parametrize("on_pending", [True, False])
def test_without_a_typed_extra_attack_the_second_roll_still_refuses(
    selected: Any, untyped: Any, on_pending: bool
) -> None:
    """Fighter 4 has no Extra Attack; Fighter 5 untyped has it untyped."""
    level = 4 if on_pending else 5
    fighter = _fighter(level, selected if on_pending else untyped)
    wolf = _wolf()
    refused = _refusal(lambda: _service(fighter, [wolf], *[_swing(fighter, wolf)] * 2))
    assert refused.kind is RefusalKind.MISSING_AUTHORITY
    assert ("classes.fighter.extra_attack" in refused.detail) is (not on_pending)


# ---------------------------------------------------------------------------
# Action Surge (P1-06)
# ---------------------------------------------------------------------------


def test_action_surge_gives_a_fighter_5_a_second_attack_action(selected: Any) -> None:
    fighter, wolf = _fighter(5, selected), _wolf()
    result = _service(fighter, [wolf], _surge(), *[_swing(fighter, wolf)] * 4)
    surge, *rolls = result.proposals
    assert _keys(surge) == [economy.SURGE]
    (spent,) = surge.sheet_effects
    assert spent.target == "usage_counter"
    assert json.loads(spent.value_json)["expended"] == 1
    assert [_keys(r) for r in rolls] == [
        [economy.ACTION, _roll_key(1, fighter)],
        [_roll_key(2, fighter)],
        [economy.SURGED_ACTION, _roll_key(3, fighter)],
        [_roll_key(4, fighter)],
    ]


def test_a_roll_beyond_the_surged_attack_action_refuses(selected: Any) -> None:
    """Fighter 2 (the per-turn bound of 5 proposals caps a Fighter 5 at four)."""
    fighter, wolf = _fighter(2, selected), _wolf()
    refused = _refusal(
        lambda: _service(fighter, [wolf], _surge(), *[_swing(fighter, wolf)] * 3)
    )
    assert refused.kind is RefusalKind.MISSING_AUTHORITY  # the C27 wording, kept


def test_action_surge_gives_a_fighter_2_a_second_attack(selected: Any) -> None:
    fighter, wolf = _fighter(2, selected), _wolf()
    result = _service(fighter, [wolf], _surge(), *[_swing(fighter, wolf)] * 2)
    assert _keys(result.proposals[2]) == [
        economy.SURGED_ACTION,
        _roll_key(2, fighter),
    ]


def test_a_second_attack_action_without_the_surge_still_refuses(selected: Any) -> None:
    fighter, wolf = _fighter(2, selected), _wolf()
    refused = _refusal(lambda: _service(fighter, [wolf], *[_swing(fighter, wolf)] * 2))
    assert refused.kind is RefusalKind.MISSING_AUTHORITY


def test_action_surge_refuses_by_name_untyped(untyped: Any) -> None:
    fighter = _fighter(2, untyped)
    refused = _refusal(lambda: _service(fighter, [], _surge()))
    assert refused.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert martial.ACTION_SURGE in refused.detail


def test_action_surge_is_taken_once_per_turn(selected: Any) -> None:
    fighter = _fighter(5, selected)
    refused = _refusal(lambda: _service(fighter, [], _surge(), _surge()))
    assert refused.kind is RefusalKind.INVALID_SELECTION
    assert "already used" in refused.detail


def test_action_surge_needs_the_feature_and_a_use_left(selected: Any) -> None:
    assert "no Action Surge" in (
        _refusal(lambda: _service(_fighter(1, selected), [], _surge())).detail
    )
    fighter = _fighter(2, selected)
    counters = tuple(
        (
            c.model_copy(update={"expended": c.maximum})
            if c.counter_id == "classes.fighter:classes.fighter.action_surge"
            else c
        )
        for c in fighter.stored.state.usage_counters or ()
    )
    spent = dataclasses.replace(
        fighter,
        stored=dataclasses.replace(
            fighter.stored,
            state=fighter.stored.state.model_copy(update={"usage_counters": counters}),
        ),
    )
    assert "no use of Action Surge is left" in (
        _refusal(lambda: _service(spent, [], _surge())).detail
    )


def test_a_surge_on_another_creatures_turn_refuses(selected: Any) -> None:
    fighter, wolf = _fighter(2, selected), _wolf()
    document = _turn(wolf)
    with pytest.raises(EdgeRefused):
        coordination.take_use(
            document,
            SubjectReference(kind="character", subject_id=fighter.subject_id),
            economy.SURGE,
        )


# ---------------------------------------------------------------------------
# Improved Critical (Champion 3)
# ---------------------------------------------------------------------------


def test_a_champion_scores_a_critical_hit_on_a_19(selected: Any) -> None:
    fighter, wolf = _fighter(3, selected), _wolf()
    dice = Script([19, 2, 3])
    record = _resolve(fighter, wolf, _swing(fighter, wolf), dice)
    assert record.outcome == "critical_success"
    assert dice.calls == ["1d20", "2d4"]  # the Club's die doubled
    assert json.loads(record.modifiers_json)["critical_from"] == 19


def test_an_18_is_an_ordinary_hit(selected: Any) -> None:
    fighter, wolf = _fighter(3, selected), _wolf()
    dice = Script([18, 2])
    record = _resolve(fighter, wolf, _swing(fighter, wolf), dice)
    assert (record.outcome, dice.calls) == ("success", ["1d20", "1d4"])


def test_the_stored_instruction_agrees_that_a_19_is_critical(selected: Any) -> None:
    """A sequence derives the outcome from the instruction's naturals."""
    fighter, wolf = _fighter(3, selected), _wolf()
    prepared = attacks.prepare(
        _swing(fighter, wolf),
        fighter,
        {attacks.subject_key(wolf): wolf},
        _turn(fighter),
    )
    seen: list[Any] = []

    class Described(Script):
        def roll_described(self, expression: str, request: Any) -> DiceResult:
            seen.append(request)
            return self.roll(expression)

    attacks.roll(prepared, Described([19, 1, 1]), fighter)
    assert (19, "critical_success") in seen[0].naturals
    assert (18, "critical_success") not in seen[0].naturals


def _prepared(fighter: TurnCharacter, wolf: TurnCreature) -> Any:
    return attacks.prepare(
        _swing(fighter, wolf),
        fighter,
        {attacks.subject_key(wolf): wolf},
        _turn(fighter),
    )


def test_a_19_hits_regardless_of_a_high_ac(selected: Any) -> None:
    """The Owner's standing SRD reading: Improved Critical's 19 is a Critical
    Hit, which hits regardless of AC (playing-the-game.md:391)."""
    fighter, wolf = _fighter(3, selected), _wolf()
    walled = dataclasses.replace(_prepared(fighter, wolf), target_ac=40)
    rolled = attacks.roll(walled, Script([19, 2, 3]), fighter)
    assert (rolled.hit, rolled.critical) == (True, True)
    missed = attacks.roll(walled, Script([18]), fighter)  # 18 + 5 < 40
    assert missed.hit is False


def test_an_ac_raising_reaction_cannot_undo_the_19(selected: Any) -> None:
    """A Parry is never asked against a fixed outcome: ``parried`` returns
    before reading its plan (a natural 20's rule)."""
    fighter, wolf = _fighter(3, selected), _wolf()
    plan = MagicMock()  # any read of the plan would show in its calls
    answered = dataclasses.replace(_prepared(fighter, wolf), parry=plan, target_ac=20)
    rolled = attacks.roll(answered, Script([19, 2, 3]), fighter)
    assert (rolled.hit, rolled.critical) == (True, True)
    assert plan.mock_calls == []


def test_improved_critical_is_for_weapons_and_unarmed_strikes_only(
    selected: Any,
) -> None:
    state = _fighter(3, selected).stored.state
    assert martial.critical_threshold(selected, state, "weapon") is not None
    assert martial.critical_threshold(selected, state, "unarmed_strike") is not None
    assert martial.critical_threshold(selected, state, "spell") is None


def test_improved_critical_stays_held_untyped(untyped: Any) -> None:
    fighter, wolf = _fighter(3, untyped), _wolf()
    dice = MagicMock()
    refused = _refusal(lambda: _resolve(fighter, wolf, _swing(fighter, wolf), dice))
    dice.roll.assert_not_called()
    assert martial.IMPROVED_CRITICAL in refused.detail


# ---------------------------------------------------------------------------
# Sneak Attack (P1-02)
# ---------------------------------------------------------------------------


def _advantaged_hit(
    selected: Any, faces: list[int], answers: list[str], **target: Any
) -> tuple[Any, Script, TurnCharacter]:
    rogue = _rogue(selected)
    wolf = _wolf(conditions=["restrained"], **target)  # attackers have Advantage
    dice = Script(faces, answers)
    record = _resolve(rogue, wolf, _swing(rogue, wolf, ability="dexterity"), dice)
    return record, dice, rogue


def test_sneak_attack_adds_its_dice_on_an_advantaged_hit(selected: Any) -> None:
    record, dice, rogue = _advantaged_hit(selected, [15, 4, 2, 3, 5], ["sneak_attack"])
    assert dice.calls == ["2d20kh1", "1d4", "2d6"]
    (question,) = dice.asked
    assert [o.option_id for o in question.options] == [
        "sneak_attack",
        "no_sneak_attack",
    ]
    provenance = json.loads(record.modifiers_json)
    assert provenance["sneak_attack"]["applied"] is True
    assert provenance["sneak_attack"]["rolled"] == [3, 5]
    assert _keys(record) == [economy.SNEAK_ATTACK_USE]
    assert record.turn_uses[0].by.subject_id == rogue.subject_id


def test_sneak_attack_dice_double_on_a_critical_hit(selected: Any) -> None:
    _, dice, _ = _advantaged_hit(selected, [20, 3, 1, 1, 1, 1, 1, 1], ["sneak_attack"])
    assert dice.calls == ["2d20kh1", "2d4", "4d6"]


def test_a_declined_sneak_attack_rolls_no_dice_and_keeps_the_use(selected: Any) -> None:
    record, dice, _ = _advantaged_hit(selected, [15, 4, 2], ["no_sneak_attack"])
    assert dice.calls == ["2d20kh1", "1d4"]
    assert record.turn_uses == ()
    assert json.loads(record.modifiers_json)["sneak_attack"]["applied"] is False


def test_without_a_decision_source_sneak_attack_is_not_forced(selected: Any) -> None:
    rogue = _rogue(selected)
    wolf = _wolf(conditions=["restrained"])
    dice = MagicMock()
    dice.roll.side_effect = Script([15, 4, 4]).roll
    record = _resolve(rogue, wolf, _swing(rogue, wolf, ability="dexterity"), dice)
    assert record.turn_uses == ()


def test_sneak_attack_is_once_per_turn(selected: Any) -> None:
    rogue = _rogue(selected)
    wolf = _wolf(conditions=["restrained"])
    used = TurnUse(
        instance=1,
        subject=SubjectReference(kind="character", subject_id=rogue.subject_id),
        key=economy.SNEAK_ATTACK_USE,
    )
    dice = Script([15, 4, 2], ["sneak_attack"])
    record = _resolve(
        rogue,
        wolf,
        _swing(rogue, wolf, ability="dexterity"),
        dice,
        _turn(rogue, (used,)),
    )
    assert dice.asked == [] and dice.calls == ["2d20kh1", "1d4"]
    assert record.turn_uses == ()


def test_without_advantage_the_ally_arm_refuses_by_name_before_any_die(
    selected: Any,
) -> None:
    rogue, wolf = _rogue(selected), _wolf()
    dice = MagicMock()
    refused = _refusal(
        lambda: _resolve(rogue, wolf, _swing(rogue, wolf, ability="dexterity"), dice)
    )
    dice.roll.assert_not_called()
    assert refused.kind is RefusalKind.MISSING_STATE
    assert "within 5 feet of the target" in refused.detail


def test_with_disadvantage_only_no_sneak_attack_is_offered(selected: Any) -> None:
    rogue = _rogue(selected, conditions=["poisoned"])  # Disadvantage on attacks
    wolf = _wolf()
    dice = Script([15, 15, 4], ["sneak_attack"])
    record = _resolve(rogue, wolf, _swing(rogue, wolf, ability="dexterity"), dice)
    assert dice.asked == [] and record.turn_uses == ()


def test_a_club_is_never_a_sneak_attack(selected: Any) -> None:
    rogue = _rogue(selected, weapon="club")
    wolf = _wolf(conditions=["restrained"])
    dice = Script([15, 4, 4], ["sneak_attack"])
    _resolve(rogue, wolf, _swing(rogue, wolf), dice)
    assert dice.asked == []


@pytest.mark.parametrize(("preference", "applied"), [("apply", True), (None, False)])
def test_a_hidden_hit_follows_the_standing_preference(
    selected: Any, preference: str | None, applied: bool
) -> None:
    rogue = _rogue(selected)
    rogue = dataclasses.replace(
        rogue,
        stored=dataclasses.replace(
            rogue.stored,
            state=rogue.stored.state.model_copy(
                update={"sneak_attack_hidden_hit": preference}
            ),
        ),
    )
    wolf = _wolf(conditions=["restrained"])
    hidden = _swing(rogue, wolf, ability="dexterity").model_copy(
        update={"visibility": RollVisibility.HIDDEN}
    )
    dice = Script([15, 4, 2, 3, 5], ["sneak_attack"])
    record = _resolve(rogue, wolf, hidden, dice)
    assert dice.asked == []  # nothing is asked after a hidden die
    assert bool(record.turn_uses) is applied


def test_no_turn_record_refuses_before_any_die(selected: Any) -> None:
    rogue = _rogue(selected)
    wolf = _wolf(conditions=["restrained"])
    dice = MagicMock()
    refused = _refusal(
        lambda: D20RulesSystemAdapter().resolve_roll(
            _swing(rogue, wolf, ability="dexterity"),
            rogue,
            None,
            dice,
            gm_cheating=False,
            subjects={attacks.subject_key(wolf): wolf},
        )
    )
    dice.roll.assert_not_called()
    assert "once per turn" in refused.detail


def test_two_hidden_hits_in_one_turn_deal_sneak_attack_once(selected: Any) -> None:
    """Through the service: the first hit's use is taken on the turn before the
    second (Light's extra attack) resolves, so the second deals none."""
    from tests.pipeline.rpg.test_weapon_attacks import hands_for

    rogue = _on(
        _character(
            {
                "cls": "classes.rogue",
                "level": 3,
                "sub": "classes.rogue.thief",
                "species": "human",
                "items": ["equipment.weapons.dagger", "equipment.weapons.dagger"],
            }
        ),
        selected,
    )
    rogue = dataclasses.replace(
        rogue,
        stored=dataclasses.replace(
            rogue.stored,
            state=rogue.stored.state.model_copy(
                update={"sneak_attack_hidden_hit": "apply"}
            ),
        ),
    )
    wolf = _wolf(conditions=["restrained"])
    main, off = rogue.items[:2]
    hands = hands_for(main, off)
    swings = [
        _proposal(wolf, main, ability="dexterity", hands=hands),
        _proposal(wolf, off, ability="dexterity", hands=hands, extra="light"),
    ]
    hidden = [
        p.model_copy(update={"visibility": RollVisibility.HIDDEN}) for p in swings
    ]
    first, second = _service(rogue, [wolf], *hidden).proposals
    assert economy.SNEAK_ATTACK_USE in _keys(first)
    assert economy.SNEAK_ATTACK_USE not in _keys(second)
    assert "sneak_attack" not in json.loads(second.modifiers_json)


def test_the_service_records_a_hidden_sneak_attacks_use_on_the_turn(
    selected: Any,
) -> None:
    rogue = _rogue(selected)
    rogue = dataclasses.replace(
        rogue,
        stored=dataclasses.replace(
            rogue.stored,
            state=rogue.stored.state.model_copy(
                update={"sneak_attack_hidden_hit": "apply"}
            ),
        ),
    )
    wolf = _wolf(conditions=["restrained"])
    hidden = _swing(rogue, wolf, ability="dexterity").model_copy(
        update={"visibility": RollVisibility.HIDDEN}
    )
    surge_free = _service(rogue, [wolf], hidden)
    assert economy.SNEAK_ATTACK_USE in _keys(surge_free.proposals[0])


def test_sneak_attacks_use_is_taken_on_another_creatures_turn() -> None:
    rogue_id = SubjectReference(
        kind="character", subject_id=_rogue(selected_index()).subject_id
    )
    document = _turn(_wolf())
    after = coordination.take_use(document, rogue_id, economy.SNEAK_ATTACK_USE)
    assert after.uses[-1].instance == 1
    with pytest.raises(EdgeRefused):
        coordination.take_use(after, rogue_id, economy.SNEAK_ATTACK_USE)
    with pytest.raises(EdgeRefused):  # an ordinary use still needs its own turn
        coordination.take_use(document, rogue_id, economy.ACTION)


class _Scoped(Script):
    """A sequence's dice: one operation scope per offer, answers in order."""

    @contextlib.contextmanager
    def operation(self, index: int, hidden: bool) -> Iterator[None]:
        yield


def test_sneak_attack_on_an_opportunity_attack_on_the_movers_turn(
    selected: Any,
) -> None:
    """The real offer path (``service._offer``): the Sojourner takes their
    Opportunity Attack on the wolf's turn, its Advantage (Restrained) makes
    it a Sneak Attack, and the once-per-turn use is the wolf's turn's."""
    from afterworlds.pipeline.rpg import reactions
    from tests.pipeline.rpg.test_character_offer import _paused_move
    from tests.pipeline.rpg.test_opportunity_attacks import (
        _service as offer_service,
    )

    rogue = _rogue(selected)
    wolf = _wolf(conditions=["restrained"])
    offer = _swing(rogue, wolf, ability="dexterity").model_copy(
        update={"reaction_to": reactions.offer_for("token-wolf")}
    )
    document = _turn(wolf)
    dice = _Scoped([15, 4, 2, 3, 5], [reactions.TAKE_ATTACK, "sneak_attack"])
    record = offer_service(document, [wolf])._offer(  # noqa: SLF001
        offer,
        "stop",
        1,
        [_paused_move(wolf)],
        rogue,
        {attacks.subject_key(wolf): wolf},
        document,
        False,
        dice,  # type: ignore[arg-type]
        dice.operation,
    )
    assert record.reaction is not None and record.reaction.taken
    assert dice.calls == ["2d20kh1", "1d4", "2d6"]
    assert json.loads(record.modifiers_json)["sneak_attack"]["applied"] is True
    assert _keys(record) == [economy.SNEAK_ATTACK_USE]
    # Taken on the wolf's turn, as a use any turn allows, once.
    rogue_ref = SubjectReference(kind="character", subject_id=rogue.subject_id)
    after = coordination.take_use(document, rogue_ref, economy.SNEAK_ATTACK_USE)
    with pytest.raises(EdgeRefused):
        coordination.take_use(after, rogue_ref, economy.SNEAK_ATTACK_USE)


@pytest.mark.parametrize(
    ("who", "on_pending", "ok"),
    [("rogue", True, True), ("rogue", False, False), ("fighter", True, False)],
)
def test_the_hidden_hit_preference_is_set_only_with_sneak_attack_typed(
    selected: Any, untyped: Any, who: str, on_pending: bool, ok: bool
) -> None:
    index = selected if on_pending else untyped
    character = _rogue(index) if who == "rogue" else _fighter(2, index)
    state = character.stored.state.model_copy(
        update={"sneak_attack_hidden_hit": "apply"}
    )
    problems = [
        p
        for p in validation.validate_character(index, state)
        if "sneak_attack_hidden_hit" in str(p)
    ]
    assert (not problems) is ok


def test_a_short_rest_regains_the_spent_action_surge(selected: Any) -> None:
    from afterworlds.ingestion.mechanical.representation import RestKind
    from afterworlds.pipeline.rpg import rest

    surge_id = "classes.fighter:classes.fighter.action_surge"
    state = _fighter(2, selected).stored.state
    counters = tuple(
        c.model_copy(update={"expended": 1}) if c.counter_id == surge_id else c
        for c in state.usage_counters or ()
    )
    spent = state.model_copy(update={"usage_counters": counters})
    regained, _ = rest._regained(selected, spent, RestKind.SHORT_REST)
    assert [
        after.expended for _, after in regained if after.counter_id == surge_id
    ] == [0]


# ---------------------------------------------------------------------------
# Martial Arts (P1-03): the gate and options, exported for the attack routes
# ---------------------------------------------------------------------------

SPEAR = ("simple", "melee", frozenset({"thrown", "versatile"}))
SHORTSWORD = ("martial", "melee", frozenset({"finesse", "light"}))
LONGSWORD = ("martial", "melee", frozenset({"versatile"}))
SHORTBOW = ("simple", "ranged", frozenset({"ammunition", "two_handed"}))


def _arts(index: Any, level: int = 1, **kw: Any) -> Any:
    monk = _on(
        _character({"cls": "classes.monk", "level": level, "species": "human"}),
        index,
    )
    shape: dict[str, Any] = dict(
        armored=False, shielded=False, attack_with=None, wielded=()
    )
    shape.update(kw)
    return martial.martial_arts(index, monk.stored.state, **shape)


@pytest.mark.parametrize(("level", "die"), [(1, "d6"), (5, "d8")])
def test_martial_arts_opens_its_die_dexterity_and_bonus_strike(
    selected: Any, level: int, die: str
) -> None:
    arts = _arts(selected, level)
    assert arts is not None and arts.die == die
    assert arts.dexterous == {"attack_roll", "damage_roll", "unarmed_strike_save_dc"}
    assert arts.bonus_unarmed_strike


@pytest.mark.parametrize(
    "kw",
    [
        dict(armored=True),
        dict(shielded=True),
        dict(attack_with=LONGSWORD),  # martial, not Light
        dict(attack_with=SHORTBOW),  # ranged
        dict(wielded=(SPEAR, LONGSWORD)),  # a non-Monk weapon in the other hand
    ],
)
def test_the_martial_arts_gate_closes(selected: Any, kw: dict[str, Any]) -> None:
    assert _arts(selected, **kw) is None


def test_monk_weapons_keep_the_gate_open(selected: Any) -> None:
    assert _arts(selected, attack_with=SPEAR, wielded=(SPEAR,)) is not None
    assert _arts(selected, attack_with=SHORTSWORD, wielded=(SHORTSWORD,)) is not None


def test_martial_arts_is_not_read_untyped(untyped: Any) -> None:
    assert _arts(untyped) is None


def test_martial_arts_is_not_a_fighters(selected: Any) -> None:
    fighter = _fighter(2, selected).stored.state
    shape: dict[str, Any] = dict(
        armored=False, shielded=False, attack_with=None, wielded=()
    )
    assert martial.martial_arts(selected, fighter, **shape) is None
