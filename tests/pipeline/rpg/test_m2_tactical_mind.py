"""Fighter Tactical Mind — CRD Issue 15d (#231) M2, R-TM-1…3.

The selected release (C28) records ``failed_check_bonus`` and
``feature_use_cost``; without the bonus (removed in memory) the feature
refuses every Fighter 2+ check by name.
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import DieSize
from afterworlds.models.enums import RollVisibility
from afterworlds.models.rpg import DiceResult, RollProposal
from afterworlds.pipeline.rpg import checks, tactical
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    Operation,
    RefusalKind,
)
from afterworlds.services.dnd5e_state import validation
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import TurnCharacter, with_effects
from tests.pipeline.rpg.c28_pending import without_families
from tests.pipeline.rpg.test_bounded_checks import THIEVES, _holding, _op
from tests.pipeline.rpg.test_grapple_route import recertified  # noqa: F401 - fixture
from tests.pipeline.rpg.test_m2_recovery import _spend_declined
from tests.pipeline.rpg.test_rage import _with_state, selected_index
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.builders import legal_character, real_index

SECOND_WIND = "classes.fighter:second_wind"


def candidate_payloads() -> list[dict[str, Any]]:
    from tests.pipeline.rpg.c28_pending import _entries

    return [
        e["fact"]
        for e in _entries()
        if (e["record_key"], e["component_key"])
        == (tactical.TACTICAL_MIND, "tactical_mind")
    ]


def typed_index() -> AuthorityIndex:
    """The selected release (C28), which records recovery and Tactical Mind."""
    return selected_index()


def _untyped() -> AuthorityIndex:
    """The negative control: C28 without Tactical Mind's bonus."""
    return without_families(selected_index(), "failed_check_bonus")


class Script:
    """Dice and decisions in order; records every question and roll."""

    def __init__(
        self, faces: list[int], answers: list[str | None] = (), **attrs: Any
    ) -> None:
        self.faces, self.answers = list(faces), list(answers)
        self.asked: list[Any] = []
        self.rolled: list[str] = []
        for k, v in attrs.items():
            setattr(self, k, v)

    def roll(self, expression: str) -> DiceResult:
        self.rolled.append(expression)
        count = int(expression.split("d")[0] or 1)
        drawn = tuple(self.faces.pop(0) for _ in range(count))
        return DiceResult(expression=expression, raw_rolls=drawn, chosen=drawn[0])

    def decide(self, described: Any) -> str | None:
        self.asked.append(described)
        return self.answers.pop(0)


class Silent:
    """A direct adapter call: no decision source."""

    def __init__(self, faces: list[int]) -> None:
        self.faces = list(faces)
        self.rolled: list[str] = []

    def roll(self, expression: str) -> DiceResult:
        self.rolled.append(expression)
        f = self.faces.pop(0)
        return DiceResult(expression=expression, raw_rolls=(f,), chosen=f)


def _fighter(
    level: int = 2, index: AuthorityIndex | None = None, **update: Any
) -> TurnCharacter:
    state = legal_character(real_index(), "classes.fighter", level, hit_die=DieSize.D10)
    character = srd_character(
        state, index=index or typed_index(), items=_holding(THIEVES)
    )
    return _with_state(character, **update) if update else character


def _athletics(visibility: RollVisibility = RollVisibility.SHOWN) -> RollProposal:
    return _op(
        "difficulty_check", ability="strength", skill="athletics", difficulty="medium"
    ).model_copy(update={"visibility": visibility})


def _resolve(
    character: TurnCharacter, dice: Any, proposal: RollProposal | None = None
) -> Any:
    return D20RulesSystemAdapter().resolve_roll(
        proposal or _athletics(), character, None, dice, gm_cheating=False
    )


def _short_by(character: TurnCharacter, proposal: RollProposal, by: int) -> int:
    """The d20 face leaving the check *by* short of its DC."""
    prepared = checks.prepare(proposal, character)
    assert prepared.dc is not None
    return prepared.dc - by - prepared.modifier


def _expended(character: TurnCharacter) -> int:
    (c,) = [
        c
        for c in character.stored.state.usage_counters or ()
        if c.counter_id == SECOND_WIND
    ]
    return c.expended


def _after(character: TurnCharacter, record: Any) -> TurnCharacter:
    return with_effects(character, list(record.sheet_effects))


# -- the selected release ---------------------------------------------------


def test_without_its_bonus_tactical_mind_refuses_a_fighter_2_check() -> None:
    fighter = _fighter(index=_untyped())
    assert tactical.typed(_untyped()) is None
    with pytest.raises(AdjudicationRefusal) as caught:
        checks.prepare(_athletics(), fighter)
    assert tactical.TACTICAL_MIND in caught.value.detail


def test_the_selected_release_types_it_and_a_fighter_2_has_gained_it() -> None:
    from afterworlds.ingestion.mechanical.representation import (
        FailedCheckBonusFact,
        FeatureUseCostFact,
    )
    from afterworlds.pipeline.rpg.recovery import typed_facts
    from afterworlds.pipeline.rpg.vision import _v

    by = {p["family"]: p for p in candidate_payloads()}
    bonus, cost = by["failed_check_bonus"], by["feature_use_cost"]
    (b,) = typed_facts(
        typed_index(), tactical.TACTICAL_MIND, "tactical_mind", FailedCheckBonusFact
    )
    assert (b.optional, b.refunded_if_still_failed) == (
        bonus["optional"],
        bonus["refunded_if_still_failed"],
    )
    assert (b.dice.count, _v(b.dice.die), b.dice.modifier) == (
        bonus["dice"]["count"],
        bonus["dice"]["die"],
        bonus["dice"]["modifier"],
    )
    (c,) = typed_facts(
        typed_index(), tactical.TACTICAL_MIND, "tactical_mind", FeatureUseCostFact
    )
    assert (c.uses, c.uses_of.record_key, c.uses_of.component_key) == (
        cost["uses"],
        cost["uses_of"]["record_key"],
        cost["uses_of"]["component_key"],
    )
    t = tactical.typed(typed_index())
    assert t == tactical.Typed(count=1, die="d10", spend=1, counter_id=SECOND_WIND)
    assert tactical.gained(typed_index(), _fighter().stored.state)
    assert not tactical.gained(typed_index(), _fighter(1).stored.state)


# -- the falsifiers (R-TM-1) ------------------------------------------------


def test_a_visible_failure_asks_and_a_success_spends_one_use() -> None:
    fighter = _fighter()
    d20 = _short_by(fighter, _athletics(), 3)
    dice = Script([d20, 4], ["use"])
    record = _resolve(fighter, dice)
    assert dice.rolled == ["1d20", "1d10"] and len(dice.asked) == 1
    assert [o.option_id for o in dice.asked[0].options] == ["use", "keep"]
    assert (record.outcome, record.total, record.dc) == (
        "success",
        record.dc + 1,
        record.dc,
    )
    provenance = json.loads(record.modifiers_json)["tactical_mind"]
    assert provenance["use_expended"] is True and provenance["faces"] == [4]
    assert _expended(_after(fighter, record)) == 1


def test_a_continued_failure_keeps_the_use() -> None:
    fighter = _fighter()
    record = _resolve(
        fighter, Script([_short_by(fighter, _athletics(), 3), 2], ["use"])
    )
    assert record.outcome == "failure" and record.total == record.dc - 1
    assert json.loads(record.modifiers_json)["tactical_mind"]["use_expended"] is False
    assert record.sheet_effects == () and _expended(_after(fighter, record)) == 0


def test_declining_keeps_the_roll_and_the_use() -> None:
    fighter = _fighter()
    dice = Script([_short_by(fighter, _athletics(), 3)], ["keep"])
    record = _resolve(fighter, dice)
    assert dice.rolled == ["1d20"] and record.outcome == "failure"
    assert record.sheet_effects == ()


def test_a_success_is_never_offered() -> None:
    fighter = _fighter()
    dice = Script([_short_by(fighter, _athletics(), 0)])
    record = _resolve(fighter, dice)
    assert record.outcome == "success" and dice.asked == [] and dice.rolled == ["1d20"]


def test_with_no_use_left_the_check_rolls_with_no_offer() -> None:
    fighter = _fighter()
    spent = _with_state(
        fighter,
        usage_counters=tuple(
            (
                x.model_copy(update={"expended": x.maximum})
                if x.counter_id == SECOND_WIND
                else x
            )
            for x in fighter.stored.state.usage_counters or ()
        ),
    )
    dice = Script([_short_by(spent, _athletics(), 3)])
    record = _resolve(spent, dice)
    assert record.outcome == "failure" and dice.asked == [] and dice.rolled == ["1d20"]


def test_a_missing_second_wind_counter_refuses_before_any_die() -> None:
    fighter = _fighter(usage_counters=())
    dice = Script([])
    with pytest.raises(AdjudicationRefusal) as caught:
        _resolve(fighter, dice)
    assert caught.value.kind is RefusalKind.MISSING_STATE and dice.rolled == []


def test_initiative_is_never_offered() -> None:
    fighter = _fighter()
    dice = Script([1])
    _resolve(fighter, dice, _op("initiative"))
    assert dice.asked == [] and dice.rolled == ["1d20"]


def test_a_contest_no_longer_refuses_and_is_never_offered() -> None:
    """A contest loss or tie is not a failed check (R-TM-1); a grapple
    escape is executed (``grapple_ops`` calls ``push``)."""
    fighter = _fighter()
    assert tactical.executed(Operation.CONTEST, fighter)
    assert tactical.executed(Operation.ESCAPE_GRAPPLE, fighter)
    assert not tactical.executed(Operation.INITIATIVE, fighter)
    prepared = checks.prepare(_athletics(), fighter)
    lost = checks.RolledCheck(
        dataclasses.replace(prepared, operation=Operation.CONTEST, dc=None), (1,), 1
    )
    dice = Script([])
    assert tactical.after(lost, fighter, dice, hidden=False) == (lost, ())
    assert dice.asked == [] and dice.rolled == []


def test_a_tool_check_is_a_sibling() -> None:
    fighter = _fighter()
    proposal = _op(
        "tool_check", check_identity="/".join(THIEVES), tool_activity="pick_a_lock"
    )
    dice = Script([_short_by(fighter, proposal, 2), 5], ["use"])
    record = _resolve(fighter, dice, proposal)
    assert record.outcome == "success" and _expended(_after(fighter, record)) == 1


def test_a_plain_ability_check_rolls_the_d10_as_an_ability_check() -> None:
    fighter = _fighter()
    proposal = _op("difficulty_check", ability="intelligence", difficulty="medium")
    dice = Script([_short_by(fighter, proposal, 1), 1], ["use"])
    record = _resolve(fighter, dice, proposal)
    assert record.outcome == "success" and dice.rolled == ["1d20", "1d10"]


def test_a_direct_call_without_a_decision_source_keeps_the_use() -> None:
    fighter = _fighter()
    dice = Silent([_short_by(fighter, _athletics(), 3)])
    record = _resolve(fighter, dice)
    assert record.outcome == "failure" and dice.rolled == ["1d20"]
    assert json.loads(record.modifiers_json)["tactical_mind"]["choice"] == "keep"


# -- hidden (R-TM-2) and the GameMaster's companion (R-TM-3) -----------------


def test_a_hidden_failure_never_asks_and_keeps_the_use_without_a_preference() -> None:
    fighter = _fighter()
    hidden = _athletics(RollVisibility.HIDDEN)
    dice = Script([_short_by(fighter, hidden, 3)])
    record = _resolve(fighter, dice, hidden)
    assert dice.asked == [] and dice.rolled == ["1d20"] and record.outcome == "failure"
    assert json.loads(record.modifiers_json)["tactical_mind"]["chosen_by"] == (
        "standing_preference"
    )


def test_a_hidden_failure_spends_under_the_standing_preference() -> None:
    fighter = _fighter(tactical_mind_hidden_fail="spend")
    hidden = _athletics(RollVisibility.HIDDEN)
    dice = Script([_short_by(fighter, hidden, 3), 9])
    record = _resolve(fighter, dice, hidden)
    assert dice.asked == [] and record.outcome == "success"
    assert _expended(_after(fighter, record)) == 1


def test_a_gamemaster_run_companion_is_asked_even_when_hidden() -> None:
    companion = dataclasses.replace(_fighter(), zero_hit_point_treatment="character")
    who = ("character", str(companion.subject_id))
    hidden = _athletics(RollVisibility.HIDDEN)
    dice = Script([_short_by(companion, hidden, 3), 8], ["use"])
    record = _resolve(companion, dice, hidden)
    assert len(dice.asked) == 1 and dice.asked[0].decider == who
    assert record.outcome == "success"


def test_the_level_gaining_tactical_mind_asks_its_hidden_preference(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Fighter 2 gains it: the level offers the preference (absent keeps
    Second Wind); Fighter 3 does not offer it again; untyped, nothing is.
    On the bound release (C28 types it), not the pending-facts index."""
    from afterworlds.models.dnd5e_state import HitPointGain
    from afterworlds.pipeline.rpg import advancement

    index, fixed = real_index(), HitPointGain(method="fixed")
    one = legal_character(
        real_index(), "classes.fighter", 1, hit_die=DieSize.D10
    ).model_copy(update={"hit_point_gains": (HitPointGain(method="level_1"),)})
    assert not validation.tactical_mind_preference_offered(index, one)
    found = advancement.level_choices(index, one, "classes.fighter")
    assert found is not None and found.tactical_preference
    kept, told = advancement.gained(index, one, "classes.fighter", fixed)
    assert kept.tactical_mind_hidden_fail is None
    assert not any("Tactical Mind" in t for t in told)
    picks = advancement.LevelPicks(tactical_mind_hidden_fail="spend")
    assert advancement.picks_refusal(found, picks) is None
    spent, told = advancement.gained(index, one, "classes.fighter", fixed, picks=picks)
    assert spent.tactical_mind_hidden_fail == "spend"
    assert any("Tactical Mind" in t for t in told)
    assert "tactical_mind_hidden_fail" not in [
        f.path for f in validation.validate_character(index, spent)
    ]
    wrong = advancement.LevelPicks(tactical_mind_hidden_fail="keep")
    assert advancement.picks_refusal(found, wrong)
    two = legal_character(index, "classes.fighter", 2, hit_die=DieSize.D10)
    later = advancement.level_choices(index, two, "classes.fighter")
    assert later is None or not later.tactical_preference
    assert advancement.picks_refusal(later, picks)
    monkeypatch.setattr(tactical, "typed", lambda _index: None)
    untyped = advancement.level_choices(index, one, "classes.fighter")
    assert untyped is None or not untyped.tactical_preference


def test_the_preference_is_admitted_only_where_gained_and_typed() -> None:
    gained = _fighter(tactical_mind_hidden_fail="spend").stored.state
    assert validation.tactical_mind_preference_offered(typed_index(), gained)
    assert not validation.tactical_mind_preference_offered(_untyped(), gained)
    assert not validation.tactical_mind_preference_offered(
        typed_index(), _fighter(1).stored.state
    )


# -- recovery: the same counter as Second Wind -------------------------------


def test_a_spent_use_returns_on_a_short_rest() -> None:
    fighter = _fighter()
    for _ in range(2):
        record = _resolve(
            fighter, Script([_short_by(fighter, _athletics(), 1), 10], ["use"])
        )
        fighter = _after(fighter, record)
    assert _expended(fighter) == 2
    dice = Script([_short_by(fighter, _athletics(), 3)])
    _resolve(fighter, dice)
    assert dice.asked == []  # none left
    rested, _ = _spend_declined(fighter)
    assert _expended(rested) == 1


# -- a grapple escape (R-TM-1: eligible) ---------------------------------------


def _escaping_fighter() -> tuple[TurnCharacter, Any]:
    from tests.pipeline.rpg.test_grapple import _grappled
    from tests.pipeline.rpg.test_grapple_route import wolf

    index = selected_index()  # C28 records grappling and Tactical Mind
    foe = wolf()
    state = legal_character(
        real_index(), "classes.fighter", 2, hit_die=DieSize.D10
    ).model_copy(update={"conditions": tuple(_grappled((foe,), escape_dc=20))})
    return srd_character(state, index=index), foe


@pytest.mark.usefixtures("recertified")
@pytest.mark.parametrize(("d10", "escaped"), [(10, True), (1, False)])
def test_a_failed_grapple_escape_offers_tactical_mind(d10: int, escaped: bool) -> None:
    from tests.pipeline.rpg.test_grapple_operations import _end
    from tests.pipeline.rpg.test_grapple_route import _resolve as _escape

    fighter, foe = _escaping_fighter()
    probe = Script([1], ["athletics", "keep"])
    kept = _escape(fighter, _end("escape_grapple", fighter, foe), foe, dice=probe)
    assert kept.outcome == "failure" and probe.rolled == ["1d20"]
    short = 15 - (kept.total - 1)  # the face that totals 15 against DC 20
    dice = Script([short, d10], ["athletics", "use"])
    record = _escape(fighter, _end("escape_grapple", fighter, foe), foe, dice=dice)
    assert dice.rolled == ["1d20", "1d10"]
    assert dice.asked[1].options[0].option_id == tactical.USE
    assert record.outcome == ("success" if escaped else "failure")
    provenance = json.loads(record.modifiers_json)["tactical_mind"]
    assert provenance["use_expended"] is escaped
    spent = [e for e in record.sheet_effects if e.target == "usage_counter"]
    assert len(spent) == (1 if escaped else 0)


def test_a_reaction_bonus_taken_on_the_d10_counts() -> None:
    """A Reaction answering the d10 (its purpose is the check's) adds to the
    check: it is never spent for nothing. The question names no number."""

    class Reacting(Script):
        def roll(self, expression: str) -> DiceResult:
            drawn = super().roll(expression)
            if expression == "1d10":
                return drawn.model_copy(update={"bonus": 3})
            return drawn

    fighter = _fighter()
    dice = Reacting([_short_by(fighter, _athletics(), 5), 2], ["use"])
    record = _resolve(fighter, dice)
    assert record.outcome == "success" and record.total == record.dc
    provenance = json.loads(record.modifiers_json)["tactical_mind"]
    assert (provenance["bonus"], provenance["reaction_bonus"]) == (2, 3)
    prompt = dice.asked[0].prompt
    assert "DC" not in prompt and str(record.dc) not in prompt
