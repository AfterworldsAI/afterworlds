"""CRD Issue 15d (#231 M1), candidate C24: the Fiend Patron's Dark One's
Blessing (``classes.md``:9682) on the adapter's routes.

Authority: the recorded, selected C24, used as recorded with no fallback
(``fiend_index`` fails if the selected release does not type the feature).
Only the controlled negatives change the rule in memory: the fact removed
(``untyped_index``: the holder's own attack that could drop its target
refuses before any die), doubled, bound to another class, or stripped of its
10-foot clause.
"""

from __future__ import annotations

import dataclasses
import json
from functools import cache
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    ClassLevelMultiple,
    KillTemporaryHitPointsFact,
)
from afterworlds.models.dnd5e_state import (
    ConditionInstance,
    ConditionKind,
    GrantSource,
    HitPoints,
    ZeroHitPointTreatment,
)
from afterworlds.models.enums import RollVisibility
from afterworlds.models.rpg import RollProposal, SheetEffect
from afterworlds.pipeline.rpg import attacks, fiend
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.grants import ability_score
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.effects import apply_effects
from afterworlds.services.dnd5e_state.turn import TurnCharacter, TurnCreature
from tests.pipeline.rpg.test_champion_c24 import _adding
from tests.pipeline.rpg.test_creature_attacks import _bite
from tests.pipeline.rpg.test_rage import selected_index
from tests.pipeline.rpg.test_weapon_attacks import CLUB, _dice, _proposal
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.builders import legal_character

FIEND = "classes.warlock.fiend_patron"
PART = (fiend.DARK_ONES_BLESSING, "dark_ones_blessing")


def _blessing(within: int | None = 10) -> KillTemporaryHitPointsFact:
    """The fact as the C24 recording states it (``within`` 10)."""
    return KillTemporaryHitPointsFact(
        modifier=AbilityScore.CHARISMA,
        plus_level=ClassLevelMultiple(class_record_key="classes.warlock", times=1),
        minimum=1,
        also_others_within_ft=within,
    )


@cache
def untyped_index() -> AuthorityIndex:
    """Removal negative: the selected C24 without the feature's typed fact
    (its progression entry kept)."""
    base = fiend_index()
    records = dict(base.records)
    record = records[PART[0]]
    components = tuple(
        (
            dataclasses.replace(
                c,
                facts=tuple(
                    f
                    for f in c.facts
                    if getattr(f.fact, "FAMILY", None)
                    is not KillTemporaryHitPointsFact.FAMILY
                ),
            )
            if c.semantic_key == PART[1]
            else c
        )
        for c in record.components
    )
    records[PART[0]] = dataclasses.replace(record, components=components)
    return dataclasses.replace(base, records=records)


@cache
def fiend_index() -> AuthorityIndex:
    """The selected release, which must be the recorded C24 typing the
    feature with the terms these tests assume. No fallback."""
    base = selected_index()
    recorded = fiend.terms(base)
    assert recorded is not None, "the selected release does not type the feature"
    assert (recorded.ability, recorded.times, recorded.minimum) == (
        AbilityScore.CHARISMA,
        1,
        1,
    )
    assert recorded.within_ft == 10
    return base


@cache
def _no_clause_index() -> AuthorityIndex:
    """Override negative: the fact without its 10-foot clause."""
    return _adding({PART: (_blessing(None),)}, untyped_index())


# -- Subjects ----------------------------------------------------------------


def _warlock(
    level: int = 3,
    index: AuthorityIndex | None = None,
    *,
    temporary: int = 0,
    source: GrantSource | None = None,
    sub: str | None = FIEND,
) -> TurnCharacter:
    index = index or fiend_index()
    state = legal_character(index, "classes.warlock", level, subclass=sub)
    hp = state.hit_points
    assert hp is not None
    state = state.model_copy(
        update={
            "hit_points": hp.model_copy(
                update={"temporary": temporary, "temporary_source": source}
            )
        }
    )
    wielded = dataclasses.replace(CLUB, equipped=True)
    return srd_character(state, items=(wielded,), index=index)


def _creature(
    hp: int,
    template: str = "animals.wolf",
    *,
    maximum: int | None = None,
    treatment: str = "monster",
    down: bool = False,
) -> TurnCreature:
    from tests.pipeline.rpg.test_weapon_attacks import _creature as made

    creature = made(template, hp=max(hp, 1))
    state = creature.stored.state
    update: dict[str, Any] = {
        "hit_points": HitPoints(current=hp, maximum=maximum or max(hp, 1), temporary=0),
        "zero_hit_point_treatment": ZeroHitPointTreatment(subject=treatment),  # type: ignore[arg-type]
    }
    if down:
        update["conditions"] = (
            ConditionInstance(
                instance_id="fiend-down",
                condition=ConditionKind.UNCONSCIOUS,
                visibility="visible",  # type: ignore[arg-type]
            ),
        )
    stored = dataclasses.replace(creature.stored, state=state.model_copy(update=update))
    return dataclasses.replace(creature, stored=stored)


def _key(subject: Any) -> tuple[str, str]:
    return attacks.subject_key(subject)


def _attack(
    target: Any, *, enemy: bool | None = True, hidden: bool = False, **facts: Any
) -> RollProposal:
    proposal = _proposal(target, CLUB, target_is_enemy=enemy, **facts)
    if hidden:
        proposal = proposal.model_copy(update={"visibility": RollVisibility.HIDDEN})
    return proposal


def _resolve(
    proposal: RollProposal, actor: TurnCharacter, subjects: list[Any], dice: Any
) -> tuple[dict[str, Any], tuple[SheetEffect, ...]]:
    adapter = D20RulesSystemAdapter()
    read = {_key(s): s for s in subjects}
    adapter.require_supported(proposal, actor, read)
    record = adapter.resolve_roll(proposal, actor, None, dice, False, read)
    return json.loads(record.modifiers_json), record.sheet_effects


def _refused(
    proposal: RollProposal, actor: TurnCharacter, subjects: list[Any]
) -> AdjudicationRefusal:
    dice = _dice((19,), (4,))
    with pytest.raises(AdjudicationRefusal) as caught:
        _resolve(proposal, actor, subjects, dice)
    assert dice.calls == []  # before any die
    return caught.value


def _gain(effects: tuple[SheetEffect, ...]) -> dict[str, Any] | None:
    found = [json.loads(e.value_json) for e in effects if e.target == "temporary_hp"]
    assert len(found) <= 1
    return found[0] if found else None


def _amount(character: TurnCharacter) -> int:
    assert character.index is not None
    score, _ = ability_score(
        character.index, character.stored.state, AbilityScore.CHARISMA
    )
    warlock = sum(c.level for c in character.stored.state.classes or ())
    return max(1, (score - 10) // 2 + warlock)


class _Deciding:
    """MagicMock-free dice that answer the operation's decision."""

    def __init__(self, answer: str | None, *, hidden: bool = False) -> None:
        self.answer = answer
        self.asked: list[Any] = []
        self.operation_hidden = hidden
        self.calls: list[str] = []

    def roll(self, expression: str) -> Any:
        from afterworlds.models.rpg import DiceResult

        self.calls.append(expression)
        face = 19 if "d20" in expression else 4
        return DiceResult(expression=expression, raw_rolls=(face,), chosen=face)

    def decide(self, request: Any) -> str | None:
        """The feature's question answered *answer*; the melee knockout
        offer (asked first, when an attack could drop its target) declined."""
        ids = [o.option_id for o in request.options]
        if fiend.TAKE not in ids:
            return "no_knock_out" if "no_knock_out" in ids else None
        self.asked.append(request)
        return self.answer


# -- The holder's own reduction ---------------------------------------------


def test_the_holders_own_kill_grants_temporary_hit_points_with_its_source() -> None:
    warlock, wolf = _warlock(), _creature(2)
    record, effects = _resolve(_attack(wolf), warlock, [wolf], _dice((19,), (4,)))
    assert record["damage"]["outcome"] == "died"
    gained = _amount(warlock)
    assert _gain(effects) == {
        "amount": gained,
        "source": {
            "record_key": fiend.DARK_ONES_BLESSING,
            "component_key": "dark_ones_blessing",
        },
    }
    blessing = record["dark_ones_blessing"]
    assert blessing["result"] == "gained" and blessing["amount"] == gained
    # The effect lands on the holder, and records its source.
    [effect] = [e for e in effects if e.target == "temporary_hp"]
    assert effect.subject_id == warlock.subject_id
    after = apply_effects(warlock.stored.state, (effect,))
    assert after.hit_points is not None
    assert after.hit_points.temporary == gained
    assert after.hit_points.temporary_source == GrantSource(
        record_key=fiend.DARK_ONES_BLESSING, component_key="dark_ones_blessing"
    )


def test_a_level_20_warlock_gains_charisma_plus_its_warlock_level() -> None:
    warlock, wolf = _warlock(20), _creature(2)
    record, effects = _resolve(_attack(wolf), warlock, [wolf], _dice((19,), (4,)))
    assert record["dark_ones_blessing"]["amount"] == _amount(warlock) >= 20
    assert _gain(effects) is not None


def test_a_target_the_gamemaster_names_no_enemy_grants_nothing() -> None:
    warlock, wolf = _warlock(), _creature(2)
    record, effects = _resolve(
        _attack(wolf, enemy=False), warlock, [wolf], _dice((19,), (4,))
    )
    assert record["dark_ones_blessing"]["result"] == "not_an_enemy"
    assert _gain(effects) is None


def test_a_hit_that_leaves_the_target_standing_grants_nothing() -> None:
    warlock, wolf = _warlock(), _creature(30, maximum=30)
    record, effects = _resolve(_attack(wolf), warlock, [wolf], _dice((19,), (4,)))
    assert record["damage"]["outcome"] == "damaged"
    assert "dark_ones_blessing" not in record and _gain(effects) is None


def test_a_miss_grants_nothing() -> None:
    warlock, wolf = _warlock(), _creature(2)
    record, effects = _resolve(_attack(wolf), warlock, [wolf], _dice((2,)))
    assert "dark_ones_blessing" not in record and _gain(effects) is None


def test_a_knockout_leaves_it_at_1_hit_point_so_no_blessing() -> None:
    warlock, wolf = _warlock(), _creature(2)
    record, effects = _resolve(
        _attack(wolf, knock_out=True), warlock, [wolf], _dice((19,), (4,))
    )
    assert record["damage"]["outcome"] == "knocked_out"
    assert "dark_ones_blessing" not in record and _gain(effects) is None


def test_undead_fortitudes_success_comes_first_so_no_blessing() -> None:
    """The zombie's save (the scripted d20 19) keeps it at 1 Hit Point."""
    warlock = _warlock()
    zombie = _creature(2, "monsters.zombies.zombie", maximum=15)
    record, effects = _resolve(_attack(zombie), warlock, [zombie], _dice((19,), (4,)))
    assert record["damage"]["outcome"] == "undead_fortitude"
    assert "dark_ones_blessing" not in record and _gain(effects) is None


def test_undead_fortitude_failing_still_reduces_it_to_0() -> None:
    warlock = _warlock()
    zombie = _creature(2, "monsters.zombies.zombie", maximum=15)
    # The attack's d20 a 19 (no Critical Hit: that skips the save outright);
    # the zombie's save then rolls 1.
    dice = _dice((19, 1), (4,))
    record, effects = _resolve(_attack(zombie), warlock, [zombie], _Lowest(dice))
    assert record["damage"]["outcome"] == "died"
    assert _gain(effects) is not None


class _Lowest:
    """The attack's d20 the highest scripted face, every later d20 the
    lowest (a save failing)."""

    def __init__(self, inner: Any) -> None:
        self.inner, self.first = inner, True
        self.calls = inner.calls

    def roll(self, expression: str) -> Any:
        from afterworlds.models.rpg import DiceResult

        result = self.inner.roll(expression)
        if "d20" in expression:
            face = max(result.raw_rolls) if self.first else min(result.raw_rolls)
            self.first = False
            return DiceResult(expression=expression, raw_rolls=(face,), chosen=face)
        return result


def test_damage_to_a_creature_already_at_0_is_no_reduction() -> None:
    """A creature the GameMaster treats as a character, dying at 0: the hit
    is a death-save failure, not a drop to 0, and nothing is asked first."""
    warlock = _warlock()
    dying = _creature(0, maximum=11, treatment="character", down=True)
    record, effects = _resolve(
        _attack(dying, enemy=None), warlock, [dying], _dice((19,), (4,))
    )
    assert "dark_ones_blessing" not in record and _gain(effects) is None


# -- The enemy fact, before any die -----------------------------------------


def test_an_attack_that_could_drop_its_target_names_whether_it_is_an_enemy() -> None:
    warlock, wolf = _warlock(), _creature(2)
    refusal = _refused(_attack(wolf, enemy=None), warlock, [wolf])
    assert refusal.kind is RefusalKind.MISSING_STATE
    assert "target_is_enemy" in refusal.detail


def test_an_attack_that_cannot_drop_its_target_needs_no_enemy_fact() -> None:
    warlock, wolf = _warlock(), _creature(30, maximum=30)
    record, effects = _resolve(
        _attack(wolf, enemy=None), warlock, [wolf], _dice((19,), (4,))
    )
    assert record["damage"]["outcome"] == "damaged" and _gain(effects) is None


def test_a_targets_vulnerability_counts_toward_the_drop() -> None:
    """The club's most (a Critical Hit's 2d4 plus Strength) is below the Hit
    Points; doubled by a Skeleton's Bludgeoning vulnerability it is not, so
    the enemy fact is asked there and not of a wolf."""
    warlock = _warlock()
    assert warlock.index is not None
    strength, _ = ability_score(
        warlock.index, warlock.stored.state, AbilityScore.STRENGTH
    )
    hp = 8 + max(0, (strength - 10) // 2) + 1
    wolf = _creature(hp, maximum=hp)
    record, _ = _resolve(_attack(wolf, enemy=None), warlock, [wolf], _dice((19,), (4,)))
    assert "damage" in record
    skeleton = _creature(hp, "monsters.skeletons.skeleton", maximum=hp)
    refusal = _refused(_attack(skeleton, enemy=None), warlock, [skeleton])
    assert refusal.kind is RefusalKind.MISSING_STATE
    assert "target_is_enemy" in refusal.detail


def test_temporary_hit_points_on_the_target_count_against_the_drop() -> None:
    warlock, wolf = _warlock(), _creature(2)
    state = wolf.stored.state
    assert state.hit_points is not None
    padded = state.model_copy(
        update={"hit_points": state.hit_points.model_copy(update={"temporary": 40})}
    )
    wolf = dataclasses.replace(
        wolf, stored=dataclasses.replace(wolf.stored, state=padded)
    )
    record, _ = _resolve(_attack(wolf, enemy=None), warlock, [wolf], _dice((19,), (4,)))
    assert record["damage"]["outcome"] == "absorbed"


def test_a_reduction_the_preflight_judged_out_fails_closed() -> None:
    """The backstop: a drop with no enemy fact never passes silently."""
    warlock, wolf = _warlock(), _creature(2)
    with pytest.raises(AdjudicationRefusal) as caught:
        fiend.after_reduction(warlock, wolf, "died", None, _dice((19,)))
    assert caught.value.kind is RefusalKind.MISSING_STATE


# -- Eligibility -------------------------------------------------------------


def test_a_warlock_without_the_fiend_patron_is_no_holder() -> None:
    assert not fiend.holds(_warlock(sub=None))
    assert not fiend.holds(_creature(2))


def test_recording_the_fiend_below_its_gain_level_is_no_holder() -> None:
    warlock = _warlock()
    state = warlock.stored.state
    assert state.classes is not None
    [cl] = state.classes
    early = srd_character(
        state.model_copy(update={"classes": (cl.model_copy(update={"level": 2}),)}),
        items=warlock.items,
        index=warlock.index,
    )
    assert fiend.holds(warlock) and not fiend.holds(early)


def test_the_amount_has_its_minimum() -> None:
    warlock = _warlock()
    found = fiend.terms(fiend_index())
    assert found is not None
    assert fiend.amount(warlock, found) == _amount(warlock)
    assert fiend.amount(warlock, dataclasses.replace(found, minimum=99)) == 99


def test_a_second_fact_is_a_shape_not_executed() -> None:
    doubled = _adding({PART: (_blessing(), _blessing())}, untyped_index())
    with pytest.raises(AdjudicationRefusal) as caught:
        fiend.terms(doubled)
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY


def test_another_class_level_is_a_shape_not_executed() -> None:
    wrong = dataclasses.replace(
        _blessing(),
        plus_level=ClassLevelMultiple(class_record_key="classes.wizard", times=1),
    )
    with pytest.raises(AdjudicationRefusal):
        fiend.terms(_adding({PART: (wrong,)}, untyped_index()))


# -- Temporary Hit Points already held ---------------------------------------


def test_none_held_gains_without_asking() -> None:
    dice = _Deciding(fiend.KEEP)
    warlock, wolf = _warlock(), _creature(2)
    record, effects = _resolve(_attack(wolf), warlock, [wolf], dice)
    assert dice.asked == [] and _gain(effects) is not None
    assert record["dark_ones_blessing"]["result"] == "gained"


@pytest.mark.parametrize(
    ("answer", "result", "taken"),
    [
        (fiend.TAKE, "replaced", True),
        (fiend.KEEP, "kept", False),
        (None, "not_asked", False),
    ],
)
def test_held_from_another_source_the_player_decides(
    answer: str | None, result: str, taken: bool
) -> None:
    warlock, wolf = _warlock(temporary=1), _creature(2)
    dice = _Deciding(answer)
    record, effects = _resolve(_attack(wolf), warlock, [wolf], dice)
    if answer is not None:
        [asked] = dice.asked
        assert [o.option_id for o in asked.options] == [fiend.TAKE, fiend.KEEP]
        assert "wolf" not in asked.prompt.lower()  # names no creature
    assert record["dark_ones_blessing"]["result"] == result
    assert (_gain(effects) is not None) is taken


def test_a_hidden_attack_never_asks_and_keeps_what_is_held() -> None:
    warlock, wolf = _warlock(temporary=1), _creature(2)
    dice = _Deciding(fiend.TAKE)
    record, effects = _resolve(_attack(wolf, hidden=True), warlock, [wolf], dice)
    assert dice.asked == [] and _gain(effects) is None
    blessing = record["dark_ones_blessing"]
    assert (blessing["result"], blessing["chosen_by"]) == ("kept", "hidden_default")
    assert blessing["held_after"] == 1


def test_a_hidden_attack_with_none_held_still_gains() -> None:
    warlock, wolf = _warlock(), _creature(2)
    dice = _Deciding(fiend.KEEP, hidden=True)
    _, effects = _resolve(_attack(wolf, hidden=True), warlock, [wolf], dice)
    assert dice.asked == [] and _gain(effects) is not None


def test_its_own_are_kept_when_larger_and_replaced_when_smaller() -> None:
    own = GrantSource(
        record_key=fiend.DARK_ONES_BLESSING, component_key="dark_ones_blessing"
    )
    dice = _Deciding(fiend.KEEP)
    rich, wolf = _warlock(temporary=99, source=own), _creature(2)
    record, effects = _resolve(_attack(wolf), rich, [wolf], dice)
    assert record["dark_ones_blessing"]["result"] == "kept_larger"
    assert _gain(effects) is None and dice.asked == []
    poor, wolf = _warlock(temporary=1, source=own), _creature(2)
    record, effects = _resolve(_attack(wolf), poor, [wolf], dice)
    assert record["dark_ones_blessing"]["result"] == "gained"
    assert _gain(effects) is not None and dice.asked == []


# -- Untyped (recorded C23) and the controlled negative -----------------------


def test_untyped_an_attack_that_could_drop_its_target_refuses_naming_it() -> None:
    warlock, wolf = _warlock(index=untyped_index()), _creature(2)
    refusal = _refused(_attack(wolf), warlock, [wolf])
    assert refusal.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert "dark_ones_blessing" in refusal.detail


def test_untyped_an_attack_that_cannot_drop_its_target_rolls() -> None:
    """The holder-wide over-refusal of C23 is gone."""
    warlock, wolf = _warlock(index=untyped_index()), _creature(30, maximum=30)
    record, _ = _resolve(_attack(wolf, enemy=None), warlock, [wolf], _dice((19,), (4,)))
    assert record["damage"]["outcome"] == "damaged"


def test_bypassing_the_guard_lets_an_untyped_drop_pass_silently(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Controlled negative: without the check before the dice, the untyped
    holder's kill would be refused only after them (the backstop)."""
    monkeypatch.setattr(fiend, "refuse_before", lambda *_a, **_k: None)
    warlock, wolf = _warlock(index=untyped_index()), _creature(2)
    dice = _dice((19,), (4,))
    with pytest.raises(AdjudicationRefusal):
        _resolve(_attack(wolf), warlock, [wolf], dice)
    assert dice.calls  # the dice were rolled: the guard is what kept them


# -- Someone else's reduction (the bystander clause) --------------------------


def test_a_creatures_drop_beside_the_holder_refuses_before_any_die() -> None:
    """A wolf bites a goblin the Fiend Warlock may stand within 10 feet of:
    no fact says where it stands or whose enemy the goblin is."""
    warlock, wolf, goblin = (
        _warlock(),
        _creature(11),
        _creature(2, "monsters.goblins.goblin_warrior"),
    )
    refusal = _refused(_bite(wolf, goblin), warlock, [wolf, goblin])
    assert refusal.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert "dark_ones_blessing" in refusal.detail and "10 feet" in refusal.detail


def test_a_creature_that_cannot_drop_its_target_beside_the_holder_rolls() -> None:
    warlock, wolf = _warlock(), _creature(11)
    goblin = _creature(30, "monsters.goblins.goblin_warrior", maximum=30)
    record, _ = _resolve(
        _bite(wolf, goblin), warlock, [wolf, goblin], _dice((19,), (3,))
    )
    assert record.get("damage")


def test_a_creatures_attack_on_the_holder_itself_is_no_bystander_case() -> None:
    warlock, wolf = _warlock(), _creature(11)
    state = warlock.stored.state
    assert state.hit_points is not None
    low = srd_character(
        state.model_copy(
            update={"hit_points": state.hit_points.model_copy(update={"current": 1})}
        ),
        items=warlock.items,
        index=warlock.index,
    )
    record, _ = _resolve(_bite(wolf, low), low, [wolf], _dice((19,), (3,)))
    assert record.get("damage")


def test_typed_without_the_clause_a_bystander_drop_is_no_question() -> None:
    warlock, wolf = _warlock(index=_no_clause_index()), _creature(11)
    goblin = _creature(2, "monsters.goblins.goblin_warrior")
    record, _ = _resolve(
        _bite(wolf, goblin), warlock, [wolf, goblin], _dice((19,), (3,))
    )
    assert record.get("damage")


def test_another_characters_attack_beside_a_holder_refuses() -> None:
    """The acting wizard's club could drop the wolf; a Fiend Warlock the
    Turn reads (the service adds the story's) may stand within 10 feet."""
    from tests.pipeline.rpg.test_weapon_attacks import _attacker

    holder, wolf = _warlock(), _creature(2)
    wizard = _attacker(CLUB)
    refusal = _refused(_attack(wolf), wizard, [wolf, holder])
    assert "dark_ones_blessing" in refusal.detail
    assert str(holder.subject_id) in refusal.detail


# -- The adjudication service: story holders and the Turn ----------------------


def _service_run(
    sheet: TurnCharacter,
    target: Any,
    story: list[Any],
    proposals: list[RollProposal],
) -> tuple[Any, Any]:
    """The real adjudication pass for *sheet*'s Turn, *story* its aura
    loader's characters, *target* every other subject it reads."""
    from afterworlds.models.enums import DiceHandling
    from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
    from tests.pipeline.rpg.test_adjudication_service import (
        _STORY_ID,
        _TURN_ID,
        _FakeProvider,
        _make_assembled,
        _make_session,
    )
    from tests.pipeline.rpg.test_turn_sequencing import actor_turn

    service = RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        subject_loader=lambda _story, _ref: target,
        coordination_loader=actor_turn(sheet),
        aura_loader=lambda _story: story,
    )
    dice = _dice((19,), (4,))
    raw = [p.model_dump(mode="json", exclude_none=True) for p in proposals]
    try:
        return (
            service.adjudicate(
                _make_assembled(),
                _make_session(DiceHandling.AI_ROLLS),
                sheet,
                dice,
                provider=_FakeProvider(raw),
                story_id=_STORY_ID,
                originating_turn_id=_TURN_ID,
            ),
            dice,
        )
    except AdjudicationRefusal as refusal:
        return refusal, dice


def test_a_story_holder_beside_anothers_drop_refuses_before_any_die() -> None:
    """The service reads the story's Fiend Warlock (not named by the Turn):
    the acting wizard's club could drop the wolf beside it."""
    from tests.pipeline.rpg.test_weapon_attacks import _attacker

    holder, wolf, wizard = _warlock(), _creature(2), _attacker(CLUB)
    refusal, dice = _service_run(wizard, wolf, [holder, wizard], [_attack(wolf)])
    assert isinstance(refusal, AdjudicationRefusal), refusal
    assert "dark_ones_blessing" in refusal.detail
    assert str(holder.subject_id) in refusal.detail
    assert dice.calls == []
    # No holder in the story: the same attack resolves.
    result, dice = _service_run(wizard, wolf, [wizard], [_attack(wolf)])
    assert not isinstance(result, AdjudicationRefusal), result
    assert dice.calls


def test_a_hidden_thrown_kill_through_the_service_keeps_what_is_held() -> None:
    """A hidden attack the service delivers (a thrown dagger: no knockout
    offer): nothing is asked and the held Temporary Hit Points are kept."""
    from tests.pipeline.rpg.test_weapon_attacks import DAGGER

    held = _warlock(temporary=1)
    warlock = srd_character(held.stored.state, items=(DAGGER,), index=held.index)
    wolf = _creature(2)
    thrown = _proposal(
        wolf,
        DAGGER,
        range="within_normal_range",
        thrown=True,
        ability="dexterity",
        hostiles_within_5_feet=(),
        target_is_enemy=True,
    ).model_copy(update={"visibility": RollVisibility.HIDDEN})
    result, dice = _service_run(warlock, wolf, [warlock], [thrown])
    assert not isinstance(result, AdjudicationRefusal), result
    assert result.sequence is None  # nothing paused to ask
    [record] = [r for r in result.proposals if "dark_ones_blessing" in r.modifiers_json]
    blessing = json.loads(record.modifiers_json)["dark_ones_blessing"]
    assert (blessing["result"], blessing["chosen_by"]) == ("kept", "hidden_default")
    assert not [e for e in record.sheet_effects if e.target == "temporary_hp"]


def test_an_unread_story_fiend_refuses_rather_than_omit_it() -> None:
    from tests.pipeline.rpg.test_weapon_attacks import _attacker

    unread = dataclasses.replace(_warlock(), index=None)
    wolf, wizard = _creature(2), _attacker(CLUB)
    refusal, dice = _service_run(wizard, wolf, [unread], [_attack(wolf)])
    assert isinstance(refusal, AdjudicationRefusal), refusal
    assert refusal.kind is RefusalKind.MISSING_AUTHORITY
    assert "dark_ones_blessing" in refusal.detail and dice.calls == []


def test_an_earlier_operations_damage_makes_a_judged_drop_wait() -> None:
    """The club cannot drop the wolf; Light's extra attack with the dagger
    was judged on Hit Points the club lowers, with no enemy fact to settle
    it."""
    from tests.pipeline.rpg.test_weapon_attacks import DAGGER, hands_for

    armed = _warlock()
    warlock = srd_character(
        armed.stored.state, items=(*armed.items, DAGGER), index=armed.index
    )
    hp = 8 + 8  # neither weapon alone can drop it (crit 2d4 + Strength)
    wolf = _creature(hp, maximum=hp)
    both = hands_for(CLUB, DAGGER)
    first = _proposal(wolf, CLUB, target_is_enemy=None, hands=both)
    second = _proposal(wolf, DAGGER, target_is_enemy=None, hands=both, extra="light")
    refusal, dice = _service_run(warlock, wolf, [warlock], [first, second])
    assert isinstance(refusal, AdjudicationRefusal), refusal
    assert refusal.kind is RefusalKind.INVALID_SELECTION, refusal
    assert "target_is_enemy" in refusal.detail and dice.calls == []


# -- The Turn's earlier damage (the service's check) -------------------------


def test_the_judged_victims_are_those_without_a_settling_fact() -> None:
    warlock, wolf = _warlock(), _creature(2)
    read = {_key(wolf): wolf}
    assert fiend.judged_on_hit_points(_attack(wolf, enemy=None), warlock, read) == {
        _key(wolf)
    }
    assert fiend.judged_on_hit_points(_attack(wolf), warlock, read) == set()
    goblin = _creature(2, "monsters.goblins.goblin_warrior")
    read[_key(goblin)] = goblin
    assert fiend.judged_on_hit_points(_bite(wolf, goblin), warlock, read) == {
        _key(goblin)
    }
    assert fiend.judged_on_hit_points(_bite(wolf, warlock), warlock, read) == set()


# -- The sheet effect ----------------------------------------------------------


def test_a_temporary_hit_point_gain_records_its_source_and_absorbing_keeps_it() -> None:
    warlock = _warlock(temporary=0)
    own = {
        "record_key": fiend.DARK_ONES_BLESSING,
        "component_key": "dark_ones_blessing",
    }

    def effect(value: object) -> SheetEffect:
        return SheetEffect(
            target="temporary_hp",
            operation="set",
            value_json=json.dumps(value),
            subject_kind="character",
            subject_id=warlock.subject_id,
        )

    gained = apply_effects(
        warlock.stored.state, (effect({"amount": 6, "source": own}),)
    )
    assert gained.hit_points is not None
    assert gained.hit_points.temporary == 6
    assert gained.hit_points.temporary_source == GrantSource(**own)
    absorbed = apply_effects(gained, (effect(2),))
    assert absorbed.hit_points is not None
    assert absorbed.hit_points.temporary_source == GrantSource(**own)
    spent = apply_effects(absorbed, (effect(0),))
    assert spent.hit_points is not None and spent.hit_points.temporary_source is None
    with pytest.raises(ValueError, match="exactly"):
        apply_effects(gained, (effect({"amount": 1}),))
