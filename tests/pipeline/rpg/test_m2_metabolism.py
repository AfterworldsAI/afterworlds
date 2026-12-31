"""CRD Issue 15d (#231 M2): Uncanny Metabolism as a Monk rolls Initiative
(``classes.md``:5097), on the selected C28 release (its schema 40
:class:`HealingFact`), through the adapter's Initiative.

Offered where it gains something and is unspent; the hero's shown roll asks
the Sojourner, a companion's the GameMaster (decider: the companion), a
hero's hidden roll asks nothing: the standing preference set when Monk 2
gains it uses it, absent saves it. A use regains all Focus, rolls the
Martial Arts die plus the Monk level as healing and spends its own counter,
which a Long Rest (not a Short one) resets. Over a running rest the choice
waits on the interruption's settlement and is offered after what it earned,
only if a benefit remains; nothing the character does comes first, and no
Focus is spent until then. With the healing fact removed in memory
(:func:`untyped`, as C27) nothing is offered.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from functools import lru_cache
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import (
    DieSize,
    HealingFact,
    RestKind,
)
from afterworlds.models.dnd5e_state import UsageCounter, ZeroHitPointTreatment
from afterworlds.models.enums import RollVisibility
from afterworlds.models.rpg import DiceResult, RollProposal
from afterworlds.pipeline.rpg import metabolism
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.rpg.c28_selected import as_candidate, without
from tests.pipeline.rpg.test_rage import (
    _applied,
    _check,
    _resolve,
    _with_state,
    selected_index,
)
from tests.pipeline.rpg.test_rest import DECLINE, _start, _step
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.builders import legal_character

FOCUS = "classes.monk:focus_points"
OPEN_HAND = "classes.monk.warrior_of_the_open_hand"
HEALING = (metabolism.UNCANNY_METABOLISM, metabolism._COMPONENT)  # noqa: SLF001


def candidate() -> Any:
    """The selected C28 release: it types Uncanny Metabolism's healing."""
    return selected_index()


@lru_cache(maxsize=1)
def untyped() -> Any:
    """The selected release less the healing fact, in memory (as C27)."""
    return without(selected_index(), *HEALING, HealingFact)


def test_the_selected_release_types_the_healing_as_the_candidate() -> None:
    assert as_candidate(selected_index(), *HEALING, HealingFact)


def _monk(
    index: Any = None, *, focus_spent: int = 2, hp: int = 3, companion: bool = False
) -> TurnCharacter:
    index = index or candidate()
    state = legal_character(index, "classes.monk", 3, subclass=OPEN_HAND)
    assert state.hit_points is not None
    counters = tuple(
        c.model_copy(update={"expended": focus_spent}) if c.counter_id == FOCUS else c
        for c in state.usage_counters or ()
    )
    state = state.model_copy(
        update={
            "usage_counters": counters,
            "hit_points": state.hit_points.model_copy(
                update={"current": hp, "maximum": 20}
            ),
        }
    )
    hero = srd_character(state, index=index)
    if companion:
        hero = replace(
            hero, zero_hit_point_treatment=ZeroHitPointTreatment(subject="character")
        )
    return hero


class _Dice:
    """Answers Uncanny Metabolism's question with *answer*; Initiative's
    d20 shows 12, the Martial Arts die 4."""

    def __init__(self, answer: str | None) -> None:
        self.answer, self.asked, self.rolled = answer, [], []  # type: ignore[var-annotated]

    @contextmanager
    def operation(self, index: int, hidden: bool) -> Iterator[None]:
        yield

    def decide(self, request: Any) -> str | None:
        if metabolism.COUNTER not in request.source_refs:
            return None
        self.asked.append(request)
        return self.answer

    def roll_described(self, expression: str, request: Any) -> DiceResult:
        return self.roll(expression)

    def roll(self, expression: str) -> DiceResult:
        self.rolled.append(expression)
        face = 12 if "d20" in expression else 4
        return DiceResult(expression=expression, raw_rolls=(face,), chosen=face)


def _initiative(monk: TurnCharacter, dice: _Dice, hidden: bool = False) -> Any:
    proposal = RollProposal(
        check_label="Initiative",
        subsystem_tag="check",
        visibility=RollVisibility.HIDDEN if hidden else RollVisibility.SHOWN,
        operation="initiative",
    )
    adapter = D20RulesSystemAdapter()
    adapter.require_supported(proposal, monk, {})
    return adapter.resolve_roll(proposal, monk, None, dice, gm_cheating=False)


def _written(record: Any, target: str) -> list[Any]:
    return [
        json.loads(e.value_json) for e in record.sheet_effects if e.target == target
    ]


def _counter(record: Any, counter_id: str) -> Any:
    found = [
        c for c in _written(record, "usage_counter") if c["counter_id"] == counter_id
    ]
    return found[-1] if found else None


def test_without_the_typed_healing_nothing_is_offered() -> None:
    dice = _Dice(metabolism.TAKE)
    record = _initiative(_monk(untyped()), dice)
    assert dice.asked == [] and dice.rolled == ["1d20"]
    assert "uncanny_metabolism" not in json.loads(record.modifiers_json)
    assert _counter(record, FOCUS) is None


def test_the_hero_takes_it_and_regains_focus_and_hit_points() -> None:
    dice = _Dice(metabolism.TAKE)
    record = _initiative(_monk(), dice)
    [asked] = dice.asked
    assert asked.decider[0] == "character" and "2 Focus Point" in asked.prompt
    assert dice.rolled == ["1d20", "1d6"]  # the Martial Arts die at Monk 3
    assert _counter(record, FOCUS)["expended"] == 0
    assert _counter(record, metabolism.COUNTER)["expended"] == 1
    assert _written(record, "current_hp")[-1] == 3 + 4 + 3  # die + Monk level
    used = json.loads(record.modifiers_json)["uncanny_metabolism"]
    assert used["result"] == "used" and used["chooser"] == "player"


def test_a_decline_spends_nothing() -> None:
    dice = _Dice(metabolism.KEEP)
    record = _initiative(_monk(), dice)
    assert len(dice.asked) == 1 and dice.rolled == ["1d20"]
    assert record.sheet_effects == () or _counter(record, FOCUS) is None
    assert json.loads(record.modifiers_json)["uncanny_metabolism"]["result"] == (
        "declined"
    )


def test_a_hidden_hero_roll_asks_nothing_and_saves_it() -> None:
    dice = _Dice(metabolism.TAKE)
    record = _initiative(_monk(), dice, hidden=True)
    assert dice.asked == [] and _counter(record, metabolism.COUNTER) is None
    assert json.loads(record.modifiers_json)["uncanny_metabolism"]["result"] == (
        "saved_for_later"
    )


def test_a_companions_is_the_gamemasters_even_hidden() -> None:
    dice = _Dice(metabolism.TAKE)
    monk = _monk(companion=True)
    record = _initiative(monk, dice, hidden=True)
    [asked] = dice.asked
    assert asked.decider == ("character", str(monk.subject_id))
    used = json.loads(record.modifiers_json)["uncanny_metabolism"]
    assert used["chooser"] == "gamemaster" and used["result"] == "used"


def test_nothing_to_gain_is_not_offered() -> None:
    dice = _Dice(metabolism.TAKE)
    record = _initiative(_monk(focus_spent=0, hp=20), dice)
    assert dice.asked == []
    assert "uncanny_metabolism" not in json.loads(record.modifiers_json)


def test_once_used_it_waits_for_a_long_rest() -> None:
    monk = _monk()
    used = _initiative(monk, _Dice(metabolism.TAKE))
    limit = _counter(used, metabolism.COUNTER)
    state = monk.stored.state.model_copy(
        update={
            "usage_counters": (
                *(monk.stored.state.usage_counters or ()),
                UsageCounter.model_validate(limit),
            )
        }
    )
    spent = replace(monk, stored=replace(monk.stored, state=state))
    dice = _Dice(metabolism.TAKE)
    _initiative(spent, dice)
    assert dice.asked == []  # Focus still expended, but the use is spent
    counter = metabolism._limit(spent)  # noqa: SLF001
    index = candidate()
    reset = metabolism.rest_reset(index, counter, RestKind.LONG_REST)
    assert reset is not None and reset[0] is not None and reset[0].expended == 0
    short = metabolism.rest_reset(index, counter, RestKind.SHORT_REST)
    assert short is not None and short[0] is None


def test_an_untyped_binding_refuses_a_spent_counters_rest() -> None:
    from afterworlds.pipeline.rpg.capability import AdjudicationRefusal

    spent = metabolism._blank().model_copy(update={"expended": 1})  # noqa: SLF001
    with pytest.raises(AdjudicationRefusal, match="does not type"):
        metabolism.rest_reset(untyped(), spent, RestKind.LONG_REST)


# ---------------------------------------------------------------------------
# The standing hidden-Initiative preference and a running rest (Persistent
# Rage's approach, Owner decision of 12 December 2026)
# ---------------------------------------------------------------------------

USE = {"uncanny_metabolism_hidden_initiative": "use"}
#: 70 minutes of a Long Rest earn a Short Rest's benefits (all Focus back).
_CREDITED = _step("interrupt", "rest-1.1", 70 * 60, **DECLINE)
#: 10 fresh minutes earn nothing.
_FRESH = _step("interrupt", "rest-1.1", 600)


def _focus(character: TurnCharacter) -> int:
    return next(
        c.expended
        for c in character.stored.state.usage_counters or ()
        if c.counter_id == FOCUS
    )


def _used(character: TurnCharacter) -> int:
    return metabolism._limit(character).expended  # noqa: SLF001


def _hp(character: TurnCharacter) -> int:
    hp = character.stored.state.hit_points
    assert hp is not None
    return hp.current


def _episode(character: TurnCharacter) -> Any:
    anchors = character.stored.state.rest_anchors
    assert anchors is not None
    return anchors.episode


def _resting(hp: int = 3, **state: Any) -> TurnCharacter:
    """The Monk 3 (2 Focus expended) in a running Long Rest."""
    monk = _monk(hp=hp)
    return _start(_with_state(monk, **state) if state else monk, "long")


def _stopped(hidden: bool = False, hp: int = 3, **state: Any) -> tuple[Any, Any]:
    """Initiative rolled over the running rest; nothing asked."""
    resting = _resting(hp, **state)
    dice = _Dice(metabolism.TAKE)
    record = _initiative(resting, dice, hidden)
    assert dice.asked == []
    return _applied(resting, record), record


def _settle(character: TurnCharacter, step: Any, dice: _Dice) -> tuple[Any, Any]:
    record = _resolve(character, step, dice=dice)
    return _applied(character, record), record


def _told(record: Any) -> dict[str, Any]:
    return json.loads(record.modifiers_json)["uncanny_metabolism"]


def test_a_hidden_roll_uses_it_by_the_standing_preference() -> None:
    dice = _Dice(metabolism.TAKE)
    record = _initiative(_with_state(_monk(), **USE), dice, hidden=True)
    assert dice.asked == [] and dice.rolled == ["1d20", "1d6"]
    used = _told(record)
    assert (used["result"], used["chosen_by"]) == ("used", "standing_preference")
    assert _counter(record, FOCUS)["expended"] == 0
    assert _written(record, "current_hp")[-1] == 3 + 4 + 3


def test_initiative_over_a_running_rest_waits_for_its_settlement() -> None:
    stopped, record = _stopped()
    assert _told(record)["result"] == "after_rest_settlement"
    episode = _episode(stopped)
    assert episode.stopped_by == "rolling_initiative"
    assert episode.metabolism_waits == "ask"
    assert (_focus(stopped), _hp(stopped), _used(stopped)) == (2, 3, 0)


def test_a_credited_interruption_gives_its_focus_first_then_offers_the_rest() -> None:
    """The Short Rest's credit regains every Focus Point; the use is then
    offered for the Hit Points still missing, and taken heals them."""
    stopped, _ = _stopped()
    dice = _Dice(metabolism.TAKE)
    after, record = _settle(stopped, _CREDITED, dice)
    [asked] = dice.asked
    assert "0 Focus Point(s) are still expended" in asked.prompt
    p = json.loads(record.modifiers_json)
    assert p["credited"] is True
    used = p["uncanny_metabolism"]
    assert (used["result"], used["focus_expended_before"]) == ("used", 0)
    assert (_focus(after), _hp(after), _used(after)) == (0, 3 + 4 + 3, 1)
    assert _episode(after).metabolism_waits is None


def test_with_nothing_left_after_the_credit_nothing_is_offered_or_spent() -> None:
    """No double regain: the rest gave the Focus back and Hit Points are
    full, so the use stays unspent for a later Initiative."""
    stopped, _ = _stopped(hp=20)
    dice = _Dice(metabolism.TAKE)
    after, record = _settle(stopped, _CREDITED, dice)
    assert dice.asked == []
    assert _told(record)["result"] == "nothing_to_regain"
    assert (_focus(after), _hp(after), _used(after)) == (0, 20, 0)


@pytest.mark.parametrize(
    ("answer", "focus", "used"), [(metabolism.KEEP, 2, 0), (metabolism.TAKE, 0, 1)]
)
def test_an_uncredited_interruption_offers_every_expended_point(
    answer: str, focus: int, used: int
) -> None:
    stopped, _ = _stopped()
    dice = _Dice(answer)
    after, record = _settle(stopped, _FRESH, dice)
    [asked] = dice.asked
    assert "2 Focus Point(s) are still expended" in asked.prompt
    assert json.loads(record.modifiers_json)["credited"] is False
    assert (_focus(after), _used(after)) == (focus, used)


def test_a_hidden_roll_over_a_rest_keeps_its_choice_and_never_asks() -> None:
    """The preference as of the hidden roll waits on the settlement, which
    applies it after the credit without a question, even if the stored
    preference changed since; the rest step names no Initiative."""
    stopped, record = _stopped(hidden=True, **USE)
    assert _episode(stopped).metabolism_waits == "use"
    assert _told(record)["result"] == "after_rest_settlement"
    changed = _with_state(stopped, uncanny_metabolism_hidden_initiative=None)
    dice = _Dice(metabolism.KEEP)
    after, settled = _settle(changed, _CREDITED, dice)
    assert dice.asked == []
    used = _told(settled)
    assert (used["result"], used["chosen_by"]) == ("used", "standing_preference")
    assert (_focus(after), _hp(after), _used(after)) == (0, 10, 1)
    label = D20RulesSystemAdapter().to_writer_view(settled).player_facing_summary
    assert label == "Long Rest interrupted"


def test_a_hidden_roll_without_the_preference_saves_it_and_waits_on_nothing() -> None:
    stopped, record = _stopped(hidden=True)
    assert _episode(stopped).metabolism_waits is None
    assert _told(record)["result"] == "saved_for_later"
    after, settled = _settle(stopped, _FRESH, _Dice(metabolism.TAKE))
    assert "uncanny_metabolism" not in json.loads(settled.modifiers_json)
    assert (_focus(after), _used(after)) == (2, 0)


def test_no_later_result_or_focus_comes_before_the_settlement() -> None:
    """No bypass: while the question waits, the character's own later
    actions are refused before any die; with any interruption unsettled
    (a hidden preference waiting too), no Focus Point is spent, so the
    credit and the use never regain Points spent after the roll."""
    from afterworlds.pipeline.rpg import martial
    from afterworlds.pipeline.rpg.capability import AdjudicationRefusal

    stopped, _ = _stopped()
    with pytest.raises(AdjudicationRefusal, match="choice waits on it"):
        _resolve(stopped, _check("athletics", "strength"))
    hidden, _ = _stopped(hidden=True, **USE)
    for waiting in (stopped, hidden):
        index = waiting.index
        assert index is not None
        held = martial.focus(index, waiting.stored.state)
        assert held is not None
        with pytest.raises(AdjudicationRefusal, match="settle it first"):
            martial.spend_focus(waiting, held, 1)
    settled, _ = _settle(stopped, _FRESH, _Dice(metabolism.KEEP))
    assert martial.unsettled_rest(settled) is None
    _resolve(settled, _check("athletics", "strength"), dice=_Dice(None))


def test_the_waiting_choice_survives_a_reload_and_settles_the_same() -> None:
    from afterworlds.models.dnd5e_state import Dnd5eCharacterState

    stopped, _ = _stopped()
    state = Dnd5eCharacterState.model_validate_json(
        stopped.stored.state.model_dump_json()
    )
    assert state == stopped.stored.state
    reloaded = replace(stopped, stored=replace(stopped.stored, state=state))
    dice = _Dice(metabolism.TAKE)
    after, _ = _settle(reloaded, _CREDITED, dice)
    assert len(dice.asked) == 1 and (_focus(after), _hp(after)) == (0, 10)


MONK = "classes.monk"


def test_the_level_gaining_uncanny_metabolism_asks_its_hidden_preference() -> None:
    """Monk 2 gains it: the level offers the preference (absent saves it for
    later); Monk 3 does not offer it again; untyped, nothing is offered."""
    from afterworlds.models.dnd5e_state import HitPointGain
    from afterworlds.pipeline.rpg import advancement
    from afterworlds.services.dnd5e_state.validation import (
        uncanny_metabolism_preference_offered,
        validate_character,
    )

    index, fixed = candidate(), HitPointGain(method="fixed")
    one = legal_character(index, MONK, 1, hit_die=DieSize.D8).model_copy(
        update={"hit_point_gains": (HitPointGain(method="level_1"),)}
    )
    assert not uncanny_metabolism_preference_offered(index, one)
    found = advancement.level_choices(index, one, MONK)
    assert found is not None and found.metabolism_preference
    kept, _ = advancement.gained(index, one, MONK, fixed)
    assert kept.uncanny_metabolism_hidden_initiative is None
    picks = advancement.LevelPicks(uncanny_metabolism_hidden_initiative="use")
    assert advancement.picks_refusal(found, picks) is None
    used, told = advancement.gained(index, one, MONK, fixed, picks=picks)
    assert used.uncanny_metabolism_hidden_initiative == "use"
    assert any("Uncanny Metabolism" in t for t in told)
    assert "uncanny_metabolism_hidden_initiative" not in [
        f.path for f in validate_character(index, used)
    ]
    wrong = advancement.LevelPicks(uncanny_metabolism_hidden_initiative="gain")
    assert advancement.picks_refusal(found, wrong)
    two = legal_character(index, MONK, 2)
    later = advancement.level_choices(index, two, MONK)
    assert later is None or not later.metabolism_preference
    assert advancement.picks_refusal(later, picks)
    c27 = advancement.level_choices(untyped(), one, MONK)
    assert c27 is None or not c27.metabolism_preference


def test_the_preference_is_validated_and_survives_a_reload() -> None:
    from afterworlds.models.dnd5e_state import Dnd5eCharacterState
    from afterworlds.services.dnd5e_state.validation import validate_character

    index = candidate()
    state = _with_state(_monk(), **USE).stored.state
    reloaded = Dnd5eCharacterState.model_validate_json(state.model_dump_json())
    assert reloaded.uncanny_metabolism_hidden_initiative == "use"
    assert validate_character(index, reloaded) == ()
    legacy = Dnd5eCharacterState.model_validate_json(
        _monk().stored.state.model_dump_json(
            exclude={"uncanny_metabolism_hidden_initiative"}
        )
    )
    assert legacy.uncanny_metabolism_hidden_initiative is None
    # Not offered: untyped, or before Monk 2.
    for where, level in ((untyped(), 3), (index, 1)):
        early = legal_character(
            where, "classes.monk", level, subclass=OPEN_HAND if level >= 3 else None
        ).model_copy(update=USE)
        failures = validate_character(where, early)
        assert [f.path for f in failures] == ["uncanny_metabolism_hidden_initiative"]
