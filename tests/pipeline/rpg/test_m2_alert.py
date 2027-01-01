"""Alert's Initiative Proficiency and Initiative Swap -- CRD Issue 15d (#231)
M2, ``feats.md``:25-29, on the selected C28 release's ``feat_rule`` facts
(:class:`FeatRuleFact`). Negative controls remove or reshape a fact in memory
and keep Alert a refused contributor, by name.

Owner route: the hero (F) and a GameMaster-run companion (R) both hold Alert.
"""

from __future__ import annotations

import json
from dataclasses import replace
from functools import lru_cache
from typing import Any
from uuid import uuid4

import pytest

from afterworlds.ingestion.mechanical.representation import (
    ConditionKind,
    FeatRule,
    FeatRuleFact,
)
from afterworlds.models.dnd5e_state import ConditionInstance, FeatSelection
from afterworlds.models.enums import ConditionVisibility, RollVisibility
from afterworlds.models.rpg import DiceResult
from afterworlds.pipeline.rpg import alert, checks, encounters
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    Operation,
    certify,
)
from afterworlds.services.companions import treatment_of
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.rpg.c28_selected import as_candidate, overridden, without
from tests.pipeline.rpg.test_encounters import _start
from tests.pipeline.rpg.test_rage import _barbarian, _with_state, selected_index
from tests.pipeline.rpg.test_relentless_persistent_rage import _wolf

PROFICIENCY = (alert.ALERT, "initiative_proficiency")
SWAP = (alert.ALERT, "initiative_swap")


@lru_cache(maxsize=1)
def typed_index() -> AuthorityIndex:
    """The selected C28 release, which types both rules itself."""
    return selected_index()


def _alert(character: TurnCharacter) -> TurnCharacter:
    state = character.stored.state
    source = (state.skill_proficiencies or ())[0].source
    return _with_state(
        character,
        feats=(
            *(state.feats or ()),
            FeatSelection(feat_record_key=alert.ALERT, source=source),
        ),
    )


def _hero(
    index: AuthorityIndex | None = None, held: bool = True, **state: Any
) -> TurnCharacter:
    hero = _barbarian(index=index or typed_index())
    hero = _alert(hero) if held else hero
    return _with_state(hero, **state) if state else hero


def _companion(held: bool = False, **state: Any) -> TurnCharacter:
    base = _barbarian(index=typed_index())
    companion = replace(
        base,
        stored=replace(base.stored, sheet_id=uuid4(), character_name="Wren"),
        zero_hit_point_treatment=treatment_of("character"),
    )
    companion = _alert(companion) if held else companion
    return _with_state(companion, **state) if state else companion


class _Script:
    """Dice with one d20 face per roll and scripted answers, in order."""

    def __init__(self, faces: list[int], answers: list[str | None]) -> None:
        self.faces, self.answers = list(faces), list(answers)
        self.asked: list[Any] = []

    def roll(self, expression: str) -> DiceResult:
        if expression.startswith("2d20"):
            raw = (self.faces.pop(0), self.faces.pop(0))
            pick = min(raw) if expression.endswith("kl1") else max(raw)
            return DiceResult(expression=expression, raw_rolls=raw, chosen=pick)
        face = self.faces.pop(0)
        return DiceResult(expression=expression, raw_rolls=(face,), chosen=face)

    def decide(self, request: Any) -> str | None:
        self.asked.append(request)
        return self.answers.pop(0) if self.answers else None


def _resolve(
    combatants: list[Any],
    dice: _Script,
    *,
    hidden: bool = False,
    tie_order: list[Any] | None = None,
    surprised: list[Any] = (),  # type: ignore[assignment]
) -> tuple[list[tuple[str, int]], dict[str, Any]]:
    hero = combatants[0]
    subjects = {
        (
            "character" if isinstance(c, TurnCharacter) else "creature",
            str(c.subject_id),
        ): c
        for c in combatants[1:]
    }
    proposal = _start(combatants, tie_order=tie_order, surprised=surprised)
    if hidden:
        proposal = proposal.model_copy(update={"visibility": RollVisibility.HIDDEN})
    adapter = D20RulesSystemAdapter()
    adapter.require_supported(proposal, hero, subjects)
    record = adapter.resolve_roll(proposal, hero, None, dice, False, subjects)
    assert record.encounter_event is not None
    order = [(str(p.subject.subject_id), p.total) for p in record.encounter_event.order]
    return order, json.loads(record.modifiers_json)


def _modifier(character: TurnCharacter) -> int:
    assert character.index is not None
    return checks.initiative_check(
        character, certify(Operation.START_ENCOUNTER, character.index)
    ).modifier


# --- Initiative Proficiency -------------------------------------------------


def test_the_selected_release_types_both_rules_as_the_candidate() -> None:
    assert alert.typed(selected_index())
    for record, component in (PROFICIENCY, SWAP):
        assert as_candidate(selected_index(), record, component, FeatRuleFact)


def test_both_rules_missing_keep_alert_a_refused_initiative_contributor() -> None:
    index = without(
        without(selected_index(), *PROFICIENCY, FeatRuleFact), *SWAP, FeatRuleFact
    )
    with pytest.raises(AdjudicationRefusal, match="feats.alert"):
        _modifier(_hero(index))
    assert not alert.typed(index)


def test_one_rule_typed_alone_keeps_alert_refused() -> None:
    """A typed bonus never silently drops the swap."""
    hero = _hero(without(selected_index(), *SWAP, FeatRuleFact))
    with pytest.raises(AdjudicationRefusal, match="feats.alert"):
        _modifier(hero)


def test_a_rule_overridden_in_another_shape_refuses_by_name() -> None:
    index = overridden(
        selected_index(),
        *SWAP,
        FeatRuleFact(rule=FeatRule.INITIATIVE_ADD_PROFICIENCY_BONUS),
    )
    with pytest.raises(
        AdjudicationRefusal, match="initiative_swap is typed in a shape"
    ):
        alert.typed(index)


def test_the_proficiency_bonus_is_always_added_to_initiative() -> None:
    plain, held = _hero(held=False), _hero()
    assert held.index is not None
    check = checks.initiative_check(
        held, certify(Operation.START_ENCOUNTER, held.index)
    )
    assert check.modifier == _modifier(plain) + 2  # level 3: +2
    assert check.breakdown["proficiency_bonus"] == 2
    assert f"feat:{alert.ALERT}" in check.authorities


# --- Initiative Swap --------------------------------------------------------


def test_the_hero_swaps_with_a_willing_companion() -> None:
    """The Sojourner chooses; the companion's willingness is the GameMaster's.
    The swap is recorded and the rolls keep their own totals."""
    hero, companion, wolf = _hero(), _companion(), _wolf()
    dice = _Script([3, 18, 10], [f"swap:{companion.subject_id}", "willing"])
    order, provenance = _resolve([hero, companion, wolf], dice)
    deciders = [a.decider for a in dice.asked]
    assert deciders == [
        ("character", str(hero.subject_id)),
        ("character", str(companion.subject_id)),
    ]
    mine = 3 + _modifier(hero)
    theirs = 18 + _modifier(companion)
    assert order[0] == (str(hero.subject_id), theirs)
    assert (str(companion.subject_id), mine) in order
    [swap] = provenance["alert_swaps"]
    assert swap["result"] == "swapped"
    assert swap["chosen_by"] == "player" and swap["willing_by"] == "gamemaster"
    assert swap["before"] == {"holder": mine, "ally": theirs}
    assert [r["total"] for r in provenance["rolls"][:2]] == [mine, theirs]


def test_a_surprised_hero_keeps_the_bonus_and_may_still_swap() -> None:
    """Surprise gives Disadvantage (the lower of two d20s); only the
    Incapacitated condition bars the swap."""
    hero, companion, wolf = _hero(), _companion(), _wolf()
    # The hero's 2d20kl1 draws 3 then 4 (keeps 3); then the companion, wolf.
    dice = _Script([3, 4, 18, 10], [f"swap:{companion.subject_id}", "willing"])
    order, provenance = _resolve([hero, companion, wolf], dice, surprised=[hero])
    mine = provenance["rolls"][0]
    assert mine["expression"] == "2d20kl1" and mine["surprised"] is True
    assert mine["breakdown"]["proficiency_bonus"] == 2
    assert order[0][0] == str(hero.subject_id)
    assert provenance["alert_swaps"][0]["result"] == "swapped"


def test_an_unwilling_ally_leaves_the_initiatives() -> None:
    hero, companion, wolf = _hero(), _companion(), _wolf()
    dice = _Script([3, 18, 10], [f"swap:{companion.subject_id}", "unwilling"])
    order, provenance = _resolve([hero, companion, wolf], dice)
    assert order[0][0] == str(companion.subject_id)
    [swap] = provenance["alert_swaps"]
    assert swap["result"] == "kept"
    assert swap["unwilling"][0]["answered_by"] == "gamemaster"


def test_declining_or_no_decision_source_keeps_the_initiative() -> None:
    hero, companion, wolf = _hero(), _companion(), _wolf()
    for answers, by in (([alert._KEEP], "player"), ([], "not_asked")):
        order, provenance = _resolve(
            [hero, companion, wolf], _Script([3, 18, 10], list(answers))
        )
        assert order[0][0] == str(companion.subject_id)
        assert provenance["alert_swaps"][0]["result"] == "kept"
        assert provenance["alert_swaps"][0]["chosen_by"] == by


def _incapacitated(character: TurnCharacter) -> TurnCharacter:
    return _with_state(
        character,
        conditions=(
            ConditionInstance(
                instance_id="inc",
                condition=ConditionKind.INCAPACITATED,
                visibility=ConditionVisibility.VISIBLE,
            ),
        ),
    )


def test_no_swap_while_the_holder_or_the_ally_is_incapacitated() -> None:
    hero, companion, wolf = _hero(), _companion(), _wolf()
    # The Incapacitated roller has Disadvantage on Initiative: two d20s.
    dice = _Script([3, 4, 18, 10], ["never asked"])
    _, provenance = _resolve([_incapacitated(hero), companion, wolf], dice)
    assert not dice.asked
    assert provenance["alert_swaps"][0]["result"] == "incapacitated"

    dice = _Script([3, 18, 19, 10], ["never asked"])
    _, provenance = _resolve([hero, _incapacitated(companion), wolf], dice)
    assert not dice.asked
    assert provenance["alert_swaps"][0]["result"] == "no_eligible_ally"


def test_a_creature_is_never_offered_as_an_ally() -> None:
    hero, wolf = _hero(), _wolf()
    dice = _Script([3, 18], ["never asked"])
    order, provenance = _resolve([hero, wolf], dice)
    assert not dice.asked
    assert provenance["alert_swaps"][0]["result"] == "no_eligible_ally"
    assert order[0][0] == str(wolf.subject_id)


def test_equal_initiatives_offer_nothing_and_the_tie_order_decides() -> None:
    hero, companion, wolf = _hero(), _companion(), _wolf()
    gap = _modifier(hero) - _modifier(companion)
    dice = _Script([10, 10 + gap, 1], ["never asked"])
    order, provenance = _resolve(
        [hero, companion, wolf], dice, tie_order=[companion, hero, wolf]
    )
    assert not dice.asked
    assert provenance["alert_swaps"][0]["result"] == "no_eligible_ally"
    assert [s for s, _ in order[:2]] == [
        str(companion.subject_id),
        str(hero.subject_id),
    ]


def test_hidden_start_never_asks_the_sojourner_absent_a_preference() -> None:
    hero, companion, wolf = _hero(), _companion(), _wolf()
    dice = _Script([3, 18, 10], ["never asked"])
    order, provenance = _resolve([hero, companion, wolf], dice, hidden=True)
    assert not dice.asked
    assert order[0][0] == str(companion.subject_id)
    assert provenance["alert_swaps"][0] == provenance["alert_swaps"][0] | {
        "result": "kept",
        "chosen_by": "standing_preference",
    }


def test_hidden_start_takes_the_higher_initiative_by_preference() -> None:
    """``take_higher``: the hero's preference picks the ally; the companion's
    willingness is still the GameMaster's (never the Sojourner's)."""
    hero = _hero(alert_hidden_initiative=alert.TAKE_HIGHER)
    companion, wolf = _companion(), _wolf()
    dice = _Script([3, 18, 10], ["willing"])
    order, provenance = _resolve([hero, companion, wolf], dice, hidden=True)
    assert [a.decider for a in dice.asked] == [("character", str(companion.subject_id))]
    assert order[0][0] == str(hero.subject_id)
    assert provenance["alert_swaps"][0]["chosen_by"] == "standing_preference"


def test_hidden_take_higher_falls_to_the_highest_willing_ally() -> None:
    """The highest ally declining is not a swap forced on anyone: the next
    highest is asked, and the hero takes that willing ally's Initiative."""
    hero = _hero(alert_hidden_initiative=alert.TAKE_HIGHER)
    high, next_, wolf = _companion(), _companion(), _wolf()
    dice = _Script([3, 18, 14, 1], ["unwilling", "willing"])
    order, provenance = _resolve([hero, high, next_, wolf], dice, hidden=True)
    assert [a.decider for a in dice.asked] == [
        ("character", str(high.subject_id)),
        ("character", str(next_.subject_id)),
    ]
    totals = dict(order)
    assert totals[str(hero.subject_id)] == 14 + _modifier(next_)
    assert totals[str(next_.subject_id)] == 3 + _modifier(hero)
    swap = provenance["alert_swaps"][0]
    assert swap["result"] == "swapped" and len(swap["unwilling"]) == 1


def test_a_companions_swap_is_the_gamemasters_and_the_hero_agrees() -> None:
    """R holds Alert: the GameMaster chooses its swap; the hero's willingness
    is the Sojourner's, on a shown start."""
    hero = _hero(held=False)
    companion, wolf = _companion(held=True), _wolf()
    dice = _Script([18, 3, 10], [f"swap:{hero.subject_id}", "willing"])
    order, provenance = _resolve([hero, companion, wolf], dice)
    assert [a.decider for a in dice.asked] == [
        ("character", str(companion.subject_id)),
        ("character", str(hero.subject_id)),
    ]
    assert order[0][0] == str(companion.subject_id)
    swap = provenance["alert_swaps"][0]
    assert swap["chosen_by"] == "gamemaster" and swap["willing_by"] == "player"


def test_hidden_the_hero_agrees_only_by_preference() -> None:
    hero = _hero(held=False)
    companion, wolf = _companion(held=True), _wolf()
    dice = _Script([18, 3, 10], [f"swap:{hero.subject_id}"])
    order, provenance = _resolve([hero, companion, wolf], dice, hidden=True)
    assert [a.decider for a in dice.asked] == [("character", str(companion.subject_id))]
    assert order[0][0] == str(hero.subject_id)
    assert provenance["alert_swaps"][0]["unwilling"][0]["answered_by"] == (
        "standing_preference"
    )


def test_two_holders_swap_once_and_keep_one_place_each() -> None:
    """F and R both hold Alert: F's swap (first) takes R, so R does not
    swap again; every combatant keeps exactly one place."""
    hero, companion, wolf = _hero(), _companion(held=True), _wolf()
    dice = _Script([3, 18, 10], [f"swap:{companion.subject_id}", "willing"])
    order, provenance = _resolve([hero, companion, wolf], dice)
    assert len(dice.asked) == 2
    first, second = provenance["alert_swaps"]
    assert first["result"] == "swapped" and second["result"] == "already_swapped"
    ids = [s for s, _ in order]
    assert (
        sorted(ids) == sorted(str(c.subject_id) for c in (hero, companion, wolf))
        and len(set(ids)) == 3
    )


def test_a_join_rolls_no_character_and_plans_no_swap() -> None:
    hero, wolf = _hero(), _wolf()
    proposal = _start([wolf], tie_order=[hero, wolf]).model_copy(
        update={"operation": "join_encounter"}
    )
    prepared = encounters.prepare_start(
        proposal, hero, {("creature", str(wolf.subject_id)): wolf}
    )
    assert prepared.swaps == ()


def test_holder_plan_is_read_before_any_die() -> None:
    hero, companion = _hero(), _companion()
    [holder] = alert.plan(
        [
            (encounters.SubjectRef(kind="character", subject_id=c.subject_id), c)
            for c in (companion, hero)
        ],
        hero,
    )
    assert holder.ally.ref.subject_id == hero.subject_id
    assert [a.ref.subject_id for a in holder.allies] == [companion.subject_id]
