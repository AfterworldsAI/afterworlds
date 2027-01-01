"""Post-roll rerolls: Heroic Inspiration and Halfling Luck in the shared dice
path (CRD Issue 15d, #231 M1; ADR-015b Group 3 post-roll amendment).

The dice-path units use stand-in sources carrying C23's fact families and
fields; the recorded C23 sources are read in ``test_reroll_turn`` and the AC1
comparison.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import pytest

from afterworlds.models.enums import ResolvedStepKind, RollPurpose
from afterworlds.models.rpg import DiceResult
from afterworlds.pipeline.rpg import rerolls
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal
from afterworlds.pipeline.rpg.dice import (
    DecisionOption,
    DecisionRequest,
    RollRequest,
    parse_expression,
    selected_indices,
    term_of,
)
from afterworlds.pipeline.rpg.models import (
    ActionSequenceIntegrityError,
    PlayerInputRequired,
    PreflightGapError,
)
from afterworlds.pipeline.rpg.steps import (
    AcceptedDecision,
    AcceptedRoll,
    SequenceDice,
    raw_values_required,
)
from afterworlds.services.dnd5e_state import authority

HERO = ("character", "6f1c0a52-5d0e-4c55-9a8e-1f6f0b1e2a01")
SEQUENCE = UUID("0b6a3c1e-3f0e-4c1a-8f7e-5b9d2a7c4e11")
LUCK = rerolls.Source(rerolls.LUCK, True, 1, "luck-digest")
HEROIC = rerolls.Source(rerolls.HEROIC, False, None, "heroic-digest")


class Scripted:
    """Backend dice that yield the given faces in order."""

    def __init__(self, *faces: int) -> None:
        self.faces = list(faces)

    def roll(self, expression: str) -> DiceResult:
        count, _, _, _ = parse_expression(expression)
        term = term_of(expression, uuid4())
        raw = tuple(self.faces.pop(0) for _ in range(count))
        kept = selected_indices(raw, term.selection_rule, term.keep_count)
        return DiceResult(
            expression=expression, raw_rolls=raw, chosen=sum(raw[i] for i in kept)
        )


def _holder(**kw: Any) -> rerolls.Holder:
    return rerolls.Holder(subject=HERO, **kw)


def _dice(backend: Any, holder: rerolls.Holder | None, **kw: Any) -> SequenceDice:
    return SequenceDice(
        backend=backend,
        sequence_id=SEQUENCE,
        actor=HERO,
        player_rolls=kw.pop("player_rolls", False),
        holders={HERO: holder} if holder is not None else {},
        **kw,
    )


def _save(**kw: Any) -> RollRequest:
    return RollRequest(
        purpose=kw.pop("purpose", RollPurpose.SAVING_THROW),
        roller=HERO,
        label="Dexterity saving throw",
        **kw,
    )


def _roll(dice: SequenceDice, expression: str, *, hidden: bool = False, **kw: Any):
    with dice.operation(0, hidden):
        return dice.roll_described(expression, _save(**kw))


def _paused(dice: SequenceDice, expression: str, **kw: Any) -> PlayerInputRequired:
    with pytest.raises(PlayerInputRequired) as caught:
        _roll(dice, expression, **kw)
    return caught.value


def _answer(
    first: SequenceDice, pause: PlayerInputRequired, option: str
) -> dict[str, Any]:
    """The replay of *first*'s run with *option* answering its question."""
    snapshot, op, index = pause.decision
    return {
        "rolls": {0: [s.roll for s in first.new_steps if s.roll is not None]},
        "accept": AcceptedDecision(snapshot, option, op, index),
    }


# ---------------------------------------------------------------------------
# Pure rules: choices, composition, hidden defaults
# ---------------------------------------------------------------------------


def test_compose_reselects_the_kept_die_under_advantage_and_disadvantage() -> None:
    advantage = term_of("2d20kh1", uuid4())
    disadvantage = term_of("2d20kl1", uuid4())
    assert rerolls.compose(advantage, (1, 7), 0, 20) == ((20, 7), 20)
    assert rerolls.compose(advantage, (1, 7), 0, 3) == ((3, 7), 7)
    assert rerolls.compose(disadvantage, (1, 7), 0, 20) == ((20, 7), 7)
    with pytest.raises(ValueError):
        rerolls.compose(advantage, (1, 7), 2, 5)
    with pytest.raises(ValueError):
        rerolls.compose(advantage, (1, 7), 0, 21)


def test_luck_rerolls_a_1_on_either_die_before_selection() -> None:
    term = term_of("2d20kh1", uuid4())
    allowed = frozenset({rerolls.LUCK})
    holder = _holder(luck=LUCK)
    purpose = RollPurpose.ATTACK
    assert rerolls.choices(holder, purpose, term, (7, 1), allowed) == (
        rerolls.Choice(rerolls.LUCK, 1, 1),
    )
    assert rerolls.choices(holder, purpose, term, (1, 7), allowed) == (
        rerolls.Choice(rerolls.LUCK, 0, 1),
    )
    # Two 1s: one die, either one, is the same choice.
    assert len(rerolls.choices(holder, purpose, term, (1, 1), allowed)) == 1
    assert rerolls.choices(holder, purpose, term, (2, 7), allowed) == ()


def test_luck_is_a_d20_tests_d20_only() -> None:
    holder = _holder(luck=LUCK)
    allowed = frozenset({rerolls.LUCK})
    assert not rerolls.choices(
        holder, RollPurpose.DAMAGE, term_of("1d20", uuid4()), (1,), allowed
    )
    assert not rerolls.choices(
        holder, RollPurpose.SAVING_THROW, term_of("1d6", uuid4()), (1,), allowed
    )
    assert not rerolls.choices(
        holder, RollPurpose.DETERMINATION, term_of("1d20", uuid4()), (1,), allowed
    )


def test_heroic_inspiration_rerolls_any_of_its_dice_but_not_lucks() -> None:
    holder = _holder(luck=LUCK, heroic=HEROIC)
    both = frozenset({rerolls.LUCK, rerolls.HEROIC})
    found = rerolls.choices(
        holder, RollPurpose.ATTACK, term_of("2d20kh1", uuid4()), (1, 12), both
    )
    assert found == (
        rerolls.Choice(rerolls.LUCK, 0, 1),
        rerolls.Choice(rerolls.HEROIC, 1, 12),
    )
    damage = rerolls.choices(
        holder, RollPurpose.DAMAGE, term_of("2d6", uuid4()), (2, 5), both
    )
    assert [c.option_id for c in damage] == [
        "heroic_inspiration:0",
        "heroic_inspiration:1",
    ]


def test_after_a_reroll_only_that_die_may_be_rerolled_again() -> None:
    holder = _holder(luck=LUCK, heroic=HEROIC)
    term = term_of("2d20kl1", uuid4())
    # Heroic Inspiration rerolled die 0 into a 1: Luck may take that die only.
    found = rerolls.choices(
        holder, RollPurpose.SAVING_THROW, term, (1, 1), frozenset({rerolls.LUCK}), 0
    )
    assert found == (rerolls.Choice(rerolls.LUCK, 0, 1),)
    # Luck rerolled die 1: Heroic Inspiration may take die 1 only, never die 0.
    found = rerolls.choices(
        holder, RollPurpose.SAVING_THROW, term, (4, 9), frozenset({rerolls.HEROIC}), 1
    )
    assert found == (rerolls.Choice(rerolls.HEROIC, 1, 9),)


def test_hidden_rolls_take_luck_and_save_heroic_inspiration_by_default() -> None:
    luck = rerolls.Choice(rerolls.LUCK, 0, 1)
    heroic = rerolls.Choice(rerolls.HEROIC, 0, 1)
    saver = _holder(luck=LUCK, heroic=HEROIC)
    spender = _holder(heroic=HEROIC, hidden_heroic=rerolls.HIDDEN_NATURAL_1)
    check = RollPurpose.ABILITY_CHECK
    assert rerolls.automatic((luck, heroic), saver, check, 20) == luck
    assert rerolls.automatic((heroic,), saver, check, 20) is None
    assert rerolls.automatic((heroic,), spender, check, 20) == heroic
    two = rerolls.Choice(rerolls.HEROIC, 0, 2)
    assert rerolls.automatic((two,), spender, check, 20) is None
    assert rerolls.automatic((heroic,), spender, RollPurpose.DAMAGE, 20) is None


def test_announce_offers_heroic_inspiration_on_a_hidden_roll_only_by_preference() -> (
    None
):
    request = _save()
    saver = _holder(heroic=HEROIC)
    spender = _holder(heroic=HEROIC, hidden_heroic=rerolls.HIDDEN_NATURAL_1)
    shown = rerolls.announce(request, saver, 20, heroic_left=True, hidden=False)
    assert [o[0] for o in shown.post_roll] == [rerolls.HEROIC]
    assert rerolls.announce(request, saver, 20, heroic_left=True, hidden=True) == (
        request
    )
    assert rerolls.announce(request, saver, 20, heroic_left=False, hidden=False) == (
        request
    )
    hidden = rerolls.announce(request, spender, 20, heroic_left=True, hidden=True)
    assert [o[0] for o in hidden.post_roll] == [rerolls.HEROIC]
    other = RollRequest(
        purpose=RollPurpose.SAVING_THROW, roller=("creature", "x"), label="save"
    )
    assert rerolls.announce(other, saver, 20, heroic_left=True, hidden=False) == other


# ---------------------------------------------------------------------------
# Typed authority (C23 shapes)
# ---------------------------------------------------------------------------


def _fact(family: str, **fields: Any) -> SimpleNamespace:
    return SimpleNamespace(
        fact=SimpleNamespace(FAMILY=family, **fields),
        qualifier=None,
        supplied_by_override_id=None,
    )


def _component(*facts: SimpleNamespace, **kw: Any) -> SimpleNamespace:
    return SimpleNamespace(
        facts=facts,
        applies_when=kw.get("applies_when"),
        supplied_by_override_id=kw.get("supplied_by"),
    )


LUCK_TYPED = _component(
    _fact("die_reroll", context="d20_test", on_face=1, must_use_new_roll=True)
)
HEROIC_TYPED = _component(
    _fact("die_reroll", context=None, on_face=None, must_use_new_roll=True),
    _fact("resource_expenditure", resource="heroic_inspiration", expended=True),
)
ONE_DIE = _component(
    _fact("advantage_die_alteration_limit", at_most_dice=1, roller_chooses=True)
)
RESOURCEFUL = _component(_fact("heroic_inspiration_gain", on_finishing="long_rest"))


class Index:
    def __init__(self, overridden: frozenset[str] = frozenset(), **parts: Any):
        self.parts = {
            ("character_origins.halfling", "luck"): LUCK_TYPED,
            ("play.d20_tests", "heroic_inspiration"): HEROIC_TYPED,
            ("play.d20_tests", "rerolls"): ONE_DIE,
            ("character_origins.human", "resourceful"): RESOURCEFUL,
        }
        for key, value in parts.items():
            self.parts[tuple(key.split("__"))] = value
        self.overridden = overridden
        # No certified release, no S1: an override here is never S1's.
        self.binding = SimpleNamespace(
            package_uuid=None,
            release_version="fake",
            mechanical_projection_uuid=None,
            override_set_uuid=None,
        )

    def component(self, record: str, key: str) -> Any:
        return self.parts.get((record, key))


@pytest.fixture(autouse=True)
def _schema_ids(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(authority, "component_schema_id", lambda c: str(id(c)))


def test_typed_luck_executes_and_lifts_the_halfling_guard() -> None:
    index: Any = Index()
    assert rerolls.luck_executable("character_origins.halfling", index)
    assert not rerolls.luck_executable("character_origins.human", index)
    untyped: Any = Index(character_origins__halfling__luck=_component())
    untyped.parts[("character_origins.halfling", "luck")] = None
    assert not rerolls.luck_executable("character_origins.halfling", untyped)


@pytest.mark.parametrize(
    "shape",
    [
        _component(
            _fact("die_reroll", context="d20_test", on_face=1, must_use_new_roll=False)
        ),
        _component(
            _fact("die_reroll", context=None, on_face=1, must_use_new_roll=True)
        ),
        _component(
            _fact("die_reroll", context="d20_test", on_face=1, must_use_new_roll=True),
            applies_when=object(),
        ),
        _component(
            _fact("die_reroll", context="d20_test", on_face=1, must_use_new_roll=True),
            _fact("resource_expenditure", resource="heroic_inspiration", expended=True),
        ),
    ],
)
def test_an_unexecutable_luck_shape_refuses_before_any_die(shape: Any) -> None:
    index: Any = Index()
    index.parts[("character_origins.halfling", "luck")] = shape
    with pytest.raises(AdjudicationRefusal):
        rerolls.luck_executable("character_origins.halfling", index)


def test_heroic_inspiration_without_its_expenditure_refuses() -> None:
    index: Any = Index()
    index.parts[("play.d20_tests", "heroic_inspiration")] = _component(
        _fact("die_reroll", context=None, on_face=None, must_use_new_roll=True)
    )
    with pytest.raises(AdjudicationRefusal):
        rerolls.hidden_preference_offered(index, "character_origins.human")


def test_a_reroll_without_the_one_die_limit_refuses() -> None:
    index: Any = Index()
    index.parts[("play.d20_tests", "rerolls")] = None
    with pytest.raises(AdjudicationRefusal) as caught:
        rerolls.luck_executable("character_origins.halfling", index)
    assert "one-die limit" in str(caught.value)


def test_an_override_of_a_reroll_refuses() -> None:
    with pytest.raises(AdjudicationRefusal):
        rerolls.luck_executable(
            "character_origins.halfling",
            Index(overridden=frozenset({"character_origins.halfling"})),  # type: ignore[arg-type]
        )


def test_setup_offers_no_preference_where_play_would_refuse_the_reroll() -> None:
    from afterworlds.services.dnd5e_state.validation import (
        heroic_inspiration_preference_offered,
    )

    human: Any = SimpleNamespace(
        species=SimpleNamespace(record_key="character_origins.human"), classes=()
    )
    assert heroic_inspiration_preference_offered(Index(), human)  # type: ignore[arg-type]
    overridden: Any = Index(overridden=frozenset({"play.d20_tests"}))
    assert not heroic_inspiration_preference_offered(overridden, human)


def test_the_hidden_preference_is_offered_with_resourceful_and_typed_heroic() -> None:
    index: Any = Index()
    assert rerolls.hidden_preference_offered(index, "character_origins.human")
    assert not rerolls.hidden_preference_offered(index, "character_origins.halfling")
    index.parts[("character_origins.human", "resourceful")] = _component()
    assert not rerolls.hidden_preference_offered(index, "character_origins.human")
    index = Index()
    index.parts[("play.d20_tests", "heroic_inspiration")] = None
    assert not rerolls.hidden_preference_offered(index, "character_origins.human")


# ---------------------------------------------------------------------------
# The shared dice path
# ---------------------------------------------------------------------------


def test_a_shown_1_asks_the_holder_and_replays_the_reroll_in_place() -> None:
    first = _dice(Scripted(1), _holder(luck=LUCK))
    pause = _paused(first, "1d20")
    snapshot, op, index = pause.decision
    assert (op, index) == (0, 0)
    assert snapshot.prompt == (
        "Dexterity saving throw: Your d20 shows 1. "
        "If you reroll, you must use the new result."
    )
    assert [o.option_id for o in snapshot.options] == ["luck:0", "keep"]
    assert snapshot.source_rule_refs == (rerolls.LUCK_REF,)
    # Only the die so far: the question is the pause.
    assert [s.roll is not None for s in first.new_steps] == [True]
    assert first.new_steps[0].roll.snapshot.adjustment_options[0].timing.value == (
        "post_roll_before_outcome"
    )

    replay = _dice(Scripted(15), _holder(luck=LUCK), **_answer(first, pause, "luck:0"))
    result = _roll(replay, "1d20")
    assert (result.raw_rolls, result.chosen) == ((15,), 15)
    decision, reroll = replay.new_steps
    assert decision.decision is not None and decision.decision.option_id == "luck:0"
    assert reroll.roll is not None
    link = reroll.roll.snapshot.reroll
    original = first.new_steps[0].roll.snapshot
    assert link is not None and link.rerolls_step_id == original.step_id
    assert (link.position, link.ability_id) == (0, rerolls.LUCK)
    assert reroll.roll.snapshot.die_index == rerolls.REROLL_STRIDE
    # The original roll stays accepted as rolled.
    assert first.new_steps[0].roll.result.raw_rolls == (1,)


def test_heroic_inspiration_alone_asks_an_optional_reroll_beside_keep() -> None:
    """Owner playtest (#231 M2): the question never reads as a compulsory
    reroll; Keep stays offered and keeps the roll."""
    first = _dice(Scripted(12), _holder(heroic=HEROIC))
    pause = _paused(first, "1d20")
    snapshot = pause.decision[0]
    assert snapshot.prompt == (
        "Dexterity saving throw: Your d20 shows 12. "
        "If you reroll, you must use the new result."
    )
    assert "A reroll must be used" not in snapshot.prompt
    assert [o.player_visible_label for o in snapshot.options] == [
        "Expend Heroic Inspiration to reroll the d20 showing 12",
        "Keep the roll",
    ]
    replay = _dice(Scripted(), _holder(heroic=HEROIC), **_answer(first, pause, "keep"))
    assert _roll(replay, "1d20").chosen == 12


def test_a_question_stored_under_the_old_wording_still_replays_as_stored() -> None:
    """A sequence paused, or answered, before the wording changed: its stored
    question is reproduced and its record keeps the wording it was asked in."""
    for holder, option, faces in (
        (_holder(luck=LUCK), "keep", ()),
        (_holder(heroic=HEROIC), "heroic_inspiration:0", (15,)),
    ):
        first = _dice(Scripted(1), holder)
        pause = _paused(first, "1d20")
        asked, op, index = pause.decision
        old = asked.model_copy(
            update={
                "prompt": asked.prompt.removesuffix(rerolls.FINAL)
                + rerolls.LEGACY_FINAL
            }
        )
        assert old.prompt.endswith(". A reroll must be used.")
        pending = {
            "rolls": {0: [s.roll for s in first.new_steps if s.roll is not None]},
            "accept": AcceptedDecision(old, option, op, index),
        }
        answered = _dice(Scripted(*faces), holder, **pending)
        _roll(answered, "1d20")
        stored = answered.new_steps[0].decision
        assert stored is not None and stored.snapshot.prompt == old.prompt
        # Any other change to the question is still refused.
        other = old.model_copy(
            update={"prompt": "Something else. A reroll must be used."}
        )
        pending["accept"] = AcceptedDecision(other, option, op, index)
        with pytest.raises(ActionSequenceIntegrityError):
            _roll(_dice(Scripted(*faces), holder, **pending), "1d20")


def test_keep_leaves_the_roll_and_asks_nothing_more() -> None:
    first = _dice(Scripted(1), _holder(luck=LUCK))
    pause = _paused(first, "1d20")
    replay = _dice(Scripted(), _holder(luck=LUCK), **_answer(first, pause, "keep"))
    assert _roll(replay, "1d20").chosen == 1
    assert len(replay.new_steps) == 1


def test_luck_on_either_advantage_die_then_the_kept_die_is_selected_again() -> None:
    first = _dice(Scripted(7, 1), _holder(luck=LUCK))
    pause = _paused(first, "2d20kh1", purpose=RollPurpose.ATTACK)
    assert [o.option_id for o in pause.decision[0].options] == ["luck:1", "keep"]
    assert "You can reroll only one of them." in pause.decision[0].prompt
    replay = _dice(Scripted(18), _holder(luck=LUCK), **_answer(first, pause, "luck:1"))
    result = _roll(replay, "2d20kh1", purpose=RollPurpose.ATTACK)
    assert (result.raw_rolls, result.chosen) == ((7, 18), 18)


def test_never_both_dice_heroic_after_luck_takes_the_same_die_only() -> None:
    holder = _holder(luck=LUCK, heroic=HEROIC)
    first = _dice(Scripted(1, 9), holder)
    pause = _paused(first, "2d20kl1")
    assert [o.option_id for o in pause.decision[0].options] == [
        "luck:0",
        "heroic_inspiration:1",
        "keep",
    ]
    second = _dice(Scripted(4), holder, **_answer(first, pause, "luck:0"))
    again = _paused(second, "2d20kl1")
    # Die 0 became a 4; only die 0 is offered now, and only to Heroic.
    assert [o.option_id for o in again.decision[0].options] == [
        "heroic_inspiration:0",
        "keep",
    ]
    assert again.decision[0].prompt.startswith(
        "Dexterity saving throw: Your d20s show 4, 9."
    )


def test_heroic_inspiration_is_spent_once_for_the_operations_record() -> None:
    holder = _holder(heroic=HEROIC)
    first = _dice(Scripted(3, 18), holder)
    pause = _paused(first, "2d20kh1")
    options = {o.option_id: o for o in pause.decision[0].options}
    assert set(options) == {"heroic_inspiration:0", "heroic_inspiration:1", "keep"}
    spend = options["heroic_inspiration:0"].provisional_effects_json
    assert '"heroic_inspiration"' in spend and '"false"' in spend
    assert options["keep"].provisional_effects_json == "[]"

    replay = _dice(
        Scripted(12, 20), holder, **_answer(first, pause, "heroic_inspiration:0")
    )
    with replay.operation(0, False):
        result = replay.roll_described("2d20kh1", _save())
        # Expended: the operation's next die offers nothing.
        later = replay.roll_described("1d20", _save())
    assert (result.raw_rolls, result.chosen) == ((12, 18), 18)
    assert later.chosen == 20
    assert later == DiceResult(expression="1d20", raw_rolls=(20,), chosen=20)
    with pytest.raises(ActionSequenceIntegrityError):
        replay.unclaimed()
    effects = rerolls.spent(replay, 0)
    assert [(e.target, e.subject_id) for e in effects] == [
        ("heroic_inspiration", UUID(HERO[1]))
    ]
    with pytest.raises(ActionSequenceIntegrityError):
        replay.unclaimed()  # the reroll itself is not yet on a record
    # The die replaced is kept for the record: 3 at position 0, now 12.
    assert replay.rerolled.pop(0) == [
        {
            "die": 0,
            "position": 0,
            "ability": "heroic_inspiration",
            "replaced": 3,
            "face": 12,
        }
    ]
    replay.unclaimed()


def test_a_paused_operation_keeps_its_expenditure_for_its_record() -> None:
    dice = _dice(Scripted(), _holder(heroic=HEROIC))
    dice._operation = 2
    dice.spent_effects[2] = [rerolls.spend(_holder(heroic=HEROIC))]
    dice.unclaimed(paused=True)
    with pytest.raises(ActionSequenceIntegrityError):
        dice.unclaimed()


def test_a_hidden_roll_never_asks_luck_is_taken() -> None:
    dice = _dice(Scripted(1, 14), _holder(luck=LUCK, heroic=HEROIC))
    result = _roll(dice, "1d20", hidden=True)
    assert result.chosen == 14
    kinds = [s.roll.kind for s in dice.new_steps if s.roll is not None]
    assert kinds == [ResolvedStepKind.HIDDEN_ROLL, ResolvedStepKind.HIDDEN_ROLL]
    assert all(s.decision is None for s in dice.new_steps)
    assert not dice.spent_effects


def test_a_hidden_natural_1_spends_heroic_inspiration_only_by_preference() -> None:
    saver = _dice(Scripted(1), _holder(heroic=HEROIC))
    assert _roll(saver, "1d20", hidden=True).chosen == 1
    assert not saver.spent_effects

    spender = _dice(
        Scripted(1, 11),
        _holder(heroic=HEROIC, hidden_heroic=rerolls.HIDDEN_NATURAL_1),
    )
    assert _roll(spender, "1d20", hidden=True).chosen == 11
    assert len(spender.spent_effects[0]) == 1

    two = _dice(
        Scripted(2), _holder(heroic=HEROIC, hidden_heroic=rerolls.HIDDEN_NATURAL_1)
    )
    assert _roll(two, "1d20", hidden=True).chosen == 2
    assert not two.spent_effects


def test_player_rolled_dice_pause_for_the_die_the_question_and_the_reroll() -> None:
    holder = _holder(luck=LUCK)
    first = _dice(Scripted(), holder, player_rolls=True)
    pause = _paused(first, "2d20kh1")
    assert pause.roll is not None and raw_values_required(pause.roll)
    submitted = AcceptedRoll(
        pause.roll,
        DiceResult(expression="2d20kh1", raw_rolls=(1, 6), chosen=6),
        ResolvedStepKind.PLAYER_ROLL,
    )
    second = _dice(Scripted(), holder, player_rolls=True, accept=submitted)
    asked = _paused(second, "2d20kh1")
    assert [o.option_id for o in asked.decision[0].options] == ["luck:0", "keep"]

    third = _dice(
        Scripted(),
        holder,
        player_rolls=True,
        rolls={0: [submitted]},
        accept=AcceptedDecision(asked.decision[0], "luck:0", 0, 0),
    )
    die = _paused(third, "2d20kh1")
    assert die.roll is not None and die.roll.reroll is not None
    assert die.roll.die_index == rerolls.REROLL_STRIDE
    assert not raw_values_required(die.roll)


KEEP_GOING = DecisionRequest(
    decider=HERO,
    prompt="Keep going?",
    options=(DecisionOption("go", "Keep going", ()),),
    source_refs=("keep-going-ref",),
)


def test_a_later_question_of_the_operation_follows_its_reroll_question() -> None:
    # Issue #211's "keep going?" reopens the operation after its attack: it
    # is numbered after the reroll question the mover's save asked, live and
    # replayed, and only it answers "was it asked".
    holder = _holder(luck=LUCK)
    first = _dice(Scripted(1), holder)
    pause = _paused(first, "1d20")
    live = _dice(Scripted(15), holder, **_answer(first, pause, "luck:0"))
    _roll(live, "1d20")
    with live.operation(0, False):
        live.after_earlier_questions(0, "keep-going-ref")
        with pytest.raises(PlayerInputRequired) as asked:
            live.decide(KEEP_GOING)
    snapshot, op, index = asked.value.decision
    assert (op, index) == (0, 1)

    reroll = AcceptedDecision(pause.decision[0], "luck:0", 0, 0)
    stored = {0: [reroll, AcceptedDecision(snapshot, "go", 0, 1)]}
    delivered = _dice(Scripted(), holder, decisions=stored)
    assert delivered.answered(0, "keep-going-ref")
    assert not _dice(Scripted(), holder, decisions={0: [reroll]}).answered(
        0, "keep-going-ref"
    )
    with delivered.operation(0, False):
        delivered.after_earlier_questions(0, "keep-going-ref")
        assert delivered.decide(KEEP_GOING) == "go"


def test_an_aggregate_report_of_a_rerollable_pool_is_refused() -> None:
    from afterworlds.models.rpg import PhysicalAggregateRollSubmission
    from afterworlds.pipeline.rpg.models import PendingRollInvalidAggregateError
    from afterworlds.pipeline.rpg.sequence import _validate_roll

    pause = _paused(_dice(Scripted(), _holder(luck=LUCK), player_rolls=True), "2d20kh1")
    aggregate = PhysicalAggregateRollSubmission(
        source="physical_self_report",
        pending_roll_request_id=uuid4(),
        expected_instruction_revision=1,
        reported_aggregate=12,
    )
    with pytest.raises(PendingRollInvalidAggregateError):
        _validate_roll(pause.roll, aggregate)
    # One die: its total is its face, so the aggregate stands.
    single = _paused(_dice(Scripted(), _holder(luck=LUCK), player_rolls=True), "1d20")
    assert _validate_roll(single.roll, aggregate).result.chosen == 12


def _contest_ledger(answer: str) -> tuple[Any, ...]:
    """The events of a real contest (the wizard's die, then the ape's) whose
    second participant holds Luck, rolls a 1 and answers its question."""
    from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
    from tests.pipeline.rpg.test_contests import (
        APE,
        _contest,
        _creature,
        _ref,
        _wizard,
    )

    wizard, ape = _wizard(), _creature(APE)
    # Stand-in holder: in play the second participant holding Luck is another
    # character; the dice path is the same.
    second = ("creature", str(ape.subject_id))

    def run(**kw: Any) -> SequenceDice:
        dice = SequenceDice(
            backend=Scripted(10, 1, 15),
            sequence_id=SEQUENCE,
            actor=("character", str(wizard.subject_id)),
            player_rolls=False,
            holders={second: rerolls.Holder(subject=second, luck=LUCK)},
            **kw,
        )
        with dice.operation(0, False):
            D20RulesSystemAdapter().resolve_roll(
                _contest(ape, wizard),
                wizard,
                None,
                dice,
                False,
                {(_ref(ape)["kind"], str(ape.subject_id)): ape},
            )
        return dice

    with pytest.raises(PlayerInputRequired) as caught:
        run()
    snapshot, op, index = caught.value.decision
    return _ledger(run(accept=AcceptedDecision(snapshot, answer, op, index)))


def _ledger(done: SequenceDice) -> tuple[Any, ...]:
    """The events a run's new steps append, in order."""
    from datetime import UTC, datetime

    from afterworlds.models.rpg import (
        ActionResolutionEvent,
        MechanicalDecisionEventPayload,
    )
    from afterworlds.pipeline.rpg.sequence import _roll_payload

    events = []
    for order, step in enumerate(done.new_steps, start=1):
        if step.roll is not None:
            payload: Any = _roll_payload(step.roll, gm_cheating=False)
            step_id = step.roll.snapshot.step_id
        else:
            assert step.decision is not None
            payload = MechanicalDecisionEventPayload(
                decision_snapshot=step.decision.snapshot,
                accepted_decision_option_id=step.decision.option_id,
                contest_resolution=step.decision.contest_resolution,
            )
            step_id = step.decision.snapshot.step_id
        events.append(
            ActionResolutionEvent(
                event_id=uuid4(),
                sequence_id=SEQUENCE,
                step_id=step_id,
                story_id=uuid4(),
                session_id=uuid4(),
                character_id=UUID(HERO[1]),
                event_order=order,
                kind=payload.kind,
                mechanical_provenance="{}",
                provisional_effects_json="[]",
                created_at=datetime(2026, 12, 14, tzinfo=UTC),
                payload=payload,
            )
        )
    return tuple(events)


def _carrying(event: Any, resolution: Any) -> Any:
    """*event* with its payload carrying *resolution* (None: carrying none)."""
    payload = event.payload.model_copy(update={"contest_resolution": resolution})
    return event.model_copy(update={"payload": payload})


def test_a_kept_die_completing_a_contest_lends_its_row_the_resolution() -> None:
    from afterworlds.pipeline.rpg.sequence import _check_contests, audit_rows

    mine, theirs, kept = _contest_ledger(rerolls.KEEP)
    resolution = kept.payload.contest_resolution
    assert resolution is not None  # the keep, not the die, carries it
    assert theirs.payload.contest_resolution is None
    assert resolution.participants[1].step_id == theirs.step_id
    _check_contests((mine, theirs, kept), ())
    first, second = audit_rows((mine, theirs, kept), uuid4())
    assert first.contest_resolution_json is None
    assert second.contest_resolution_json == resolution.model_dump_json()


def test_a_contest_resolution_off_its_completing_step_fails_closed() -> None:
    from afterworlds.pipeline.rpg.contests import compare
    from afterworlds.pipeline.rpg.sequence import _check_contests, audit_rows

    mine, theirs, kept = _contest_ledger(rerolls.KEEP)
    resolution = kept.payload.contest_resolution
    orphan = resolution.model_copy(update={"contest_id": uuid4()})
    a, b = resolution.participants
    mislinked = compare(
        resolution.contest_id,
        (a.subject, a.step_id, a.total),
        (b.subject, uuid4(), b.total),
        resolution.certificate,
    )
    misvalued = compare(
        resolution.contest_id,
        (a.subject, a.step_id, a.total + 7),
        (b.subject, b.step_id, b.total),
        resolution.certificate,
    )
    # An unrelated die and its kept question after the contest settled.
    plain = _dice(Scripted(1), _holder(luck=LUCK))
    replay = _dice(
        Scripted(), _holder(luck=LUCK), **_answer(plain, _paused(plain, "1d20"), "keep")
    )
    _roll(replay, "1d20")
    later, later_kept = _ledger(plain) + _ledger(replay)
    bad = {
        "orphan": (mine, theirs, _carrying(kept, orphan)),
        "moved to the first die": (_carrying(mine, resolution), theirs, kept),
        "moved off the keep": (
            mine,
            _carrying(theirs, resolution),
            _carrying(kept, None),
        ),
        "duplicated": (mine, _carrying(theirs, resolution), kept),
        "not a keep": (
            mine,
            theirs,
            kept.model_copy(
                update={
                    "payload": kept.payload.model_copy(
                        update={"accepted_decision_option_id": "luck:0"}
                    )
                }
            ),
        ),
        "mislinked": (mine, theirs, _carrying(kept, mislinked)),
        "after an unrelated die": (
            mine,
            theirs,
            _carrying(kept, None),
            later,
            _carrying(later_kept, resolution),
        ),
    }
    for name, events in bad.items():
        with pytest.raises(ActionSequenceIntegrityError):
            _check_contests(events, ())
            pytest.fail(f"replay accepted: {name}")
        with pytest.raises(ActionSequenceIntegrityError):
            audit_rows(events, uuid4())
            pytest.fail(f"audit accepted: {name}")
    # A copy in the right place whose value its events do not reproduce.
    with pytest.raises(ActionSequenceIntegrityError):
        _check_contests((mine, theirs, _carrying(kept, misvalued)), ())
    with pytest.raises(ActionSequenceIntegrityError):
        audit_rows((kept,), uuid4())


def test_a_characters_die_before_binding_fails_closed() -> None:
    dice = SequenceDice(
        backend=Scripted(5), sequence_id=SEQUENCE, actor=HERO, player_rolls=False
    )
    with pytest.raises(ActionSequenceIntegrityError):
        _roll(dice, "1d20")


def test_without_a_holder_nothing_is_offered() -> None:
    # Controlled negative: the same 1 with the holder unbound asks nothing.
    dice = _dice(Scripted(1), None)
    assert _roll(dice, "1d20").chosen == 1
    assert dice.new_steps[0].roll.snapshot.adjustment_options == ()


def test_preflight_and_bind_refuse_a_holder_without_a_sequence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    found = {HERO: _holder(luck=LUCK)}
    monkeypatch.setattr(rerolls, "holders", lambda actor, subjects: found)
    with pytest.raises(AdjudicationRefusal):
        rerolls.preflight(None, {}, sequences=False)  # type: ignore[arg-type]
    assert rerolls.preflight(None, {}, sequences=True) == found  # type: ignore[arg-type]
    with pytest.raises(PreflightGapError):
        rerolls.bind(Scripted(), None, {})  # type: ignore[arg-type]
    dice = _dice(Scripted(), None)

    class Counting:
        def __init__(self, inner: Any) -> None:
            self._inner = inner

    rerolls.bind(Counting(dice), None, {})  # type: ignore[arg-type]
    assert dice.holders == found
