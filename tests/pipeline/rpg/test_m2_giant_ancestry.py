"""#231 M2 (hero lane): Giant Ancestry and Stonecunning as the selected
release records them (the C28 candidate's facts), through the adapter and
the Turn.

* Fire's Burn, Frost's Chill and Hill's Tumble: the Goliath hero's weapon hit
  offers the benefit (asked; one use), checked before any die.
* Stone's Endurance: a creature attack's hit offers it with the hit's damage
  (:mod:`.hit_defense`); every other damage keeps the C27 hold.
* Storm's Thunder: a creature attack's hit offers it after the damage
  (asked; the Reaction, one use, 1d8 Thunder to the attacker); every other
  damage keeps the C27 hold. Cloud's Jaunt is in
  ``test_m2_species_map``.
* Stonecunning: the candidate types its activation, cost and Proficiency
  Bonus uses; it starts and stands. On C27 it is refused by name.

Every fact read is the candidate's own; nothing is injected.
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    ConditionKind,
    DamageType,
    RestKind,
)
from afterworlds.models.dnd5e_state import Dnd5eCharacterState, VocabularyChoice
from afterworlds.models.enums import RollVisibility
from afterworlds.models.rpg import RollProposal
from afterworlds.pipeline.rpg import (
    economy,
    hit_defense,
    mastery,
    species_traits,
)
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal
from afterworlds.pipeline.rpg.defense import refuse_damage_contributors
from afterworlds.services.dnd5e_state import validation
from afterworlds.services.dnd5e_state.turn import TurnCharacter, with_effects
from tests.pipeline.rpg.c28_pending import (
    CANDIDATE,
    _entries,
    require_recorded,
    without_families,
)
from tests.pipeline.rpg.c28_species import ACTIVE, STONECUNNING
from tests.pipeline.rpg.test_ac1_contributor_comparison import _character
from tests.pipeline.rpg.test_m2_hit_defense import _attack, _hp, _Table
from tests.pipeline.rpg.test_m2_martial import Script, _resolve, _swing, _turn, _wolf
from tests.pipeline.rpg.test_rage import selected_index
from tests.pipeline.rpg.test_retaliation import _play
from tests.pipeline.rpg.test_weapon_attacks import _creature
from tests.services.dnd5e_state import builders

pytestmark = pytest.mark.skipif(
    not CANDIDATE.exists(), reason="the C28 candidate (review lane) is not here"
)

GA = species_traits.GIANT_ANCESTRY


#: The C27 families the species facts also use (kept by a C27 binding).
_C27_FAMILIES = frozenset({"uses_until_rest", "action_economy"})


def _typed() -> Any:
    """The selected release, which must record the species facts itself."""
    return require_recorded(selected_index(), *ACTIVE, STONECUNNING)


def _c27() -> Any:
    """A binding that types none of the active species facts (as C27 did)."""
    where = {*ACTIVE, STONECUNNING}
    families = {
        e["fact"]["family"]
        for e in _entries()
        if (e["record_key"], e["component_key"]) in where
    }
    return without_families(selected_index(), *(families - _C27_FAMILIES))


@pytest.fixture(scope="module")
def typed() -> Any:
    return _typed()


def ancestry(state: Dnd5eCharacterState, giant: str) -> Dnd5eCharacterState:
    """*state* as a real Goliath sheet: nothing the builder's Elf granted kept,
    the Goliath's own walk Speed, and its Giant Ancestry chosen under the
    Goliath component that states it (``builders.choice``)."""
    from tests.pipeline.orchestrator.test_m2_species_turns import _swapped

    index = selected_index()
    state = _swapped(index, state, species_traits.GOLIATH, None)
    picked = builders.choice(
        index,
        "giant-ancestry",
        species_traits.GOLIATH,
        "giant_ancestry",
        VocabularyChoice(vocabulary="giant_ancestry", value=giant),
    )
    return state.model_copy(update={"choices": (*(state.choices or ()), picked)})


def _goliath(index: Any, giant: str, **spec: Any) -> TurnCharacter:
    made = _character(
        {
            # Level 2: no subclass to record; Proficiency Bonus 2 (two uses).
            "cls": "classes.fighter",
            "level": 2,
            "species": "goliath",
            "items": ["equipment.weapons.club"],
            **spec,
        }
    )
    hp = made.stored.state.hit_points
    assert hp is not None
    fresh = hp.model_copy(update={"current": 60, "maximum": 60})
    state = ancestry(made.stored.state, giant).model_copy(update={"hit_points": fresh})
    made = dataclasses.replace(
        made, stored=dataclasses.replace(made.stored, state=state)
    )
    return dataclasses.replace(made, index=index)


@pytest.mark.parametrize(
    "spec", [{}, {"level": 5, "sub": "classes.fighter.champion"}], ids=["2", "5"]
)
def test_the_goliath_sheets_are_legal(typed: Any, spec: dict[str, Any]) -> None:
    """The sheets these tests play are ones the store admits: nothing
    reported by validation or readiness."""
    state = _goliath(typed, "frost_giant", **spec).stored.state
    assert not validation.validate_character(typed, state)
    assert not validation.character_readiness(typed, state)


def _counter(effects: Any, subject: Any) -> Any:
    found = [
        json.loads(e.value_json)
        for e in effects
        if e.target == "usage_counter" and e.subject_id == subject.subject_id
    ]
    return found[-1] if found else None


# ---------------------------------------------------------------------------
# The benefit read from the sheet and the candidate
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("giant", "kind", "dice", "damage"),
    [
        ("cloud_giant", "teleport", None, None),
        ("fire_giant", "hit_extra_damage", "1d10", DamageType.FIRE),
        ("frost_giant", "hit_extra_damage", "1d6", DamageType.COLD),
        ("hill_giant", "hit_prone", None, None),
        ("stone_giant", "damage_reduction_reaction", "1d12", None),
        ("storm_giant", "damaged_retaliation_reaction", "1d8", DamageType.THUNDER),
    ],
)
def test_each_recorded_ancestry_reads_its_own_benefit(
    typed: Any, giant: str, kind: str, dice: str | None, damage: Any
) -> None:
    found = species_traits.benefit(_goliath(typed, giant))
    assert found is not None
    assert (found.kind, found.dice, found.damage_type) == (kind, dice, damage)
    # C27 types none: every caller keeps its hold.
    assert species_traits.benefit(_goliath(_c27(), giant)) is None


# ---------------------------------------------------------------------------
# Fire's Burn, Frost's Chill, Hill's Tumble on the hero's weapon hit
# ---------------------------------------------------------------------------


def _hit(giant: str, answers: list[str], index: Any) -> tuple[Any, Any, Any, Script]:
    hero, wolf = _goliath(index, giant), _wolf()
    # d20 18 hits; the club's 1d4 shows 3; the benefit's die shows 5.
    dice = Script([18, 3, 5], answers)
    record = _resolve(hero, wolf, _swing(hero, wolf), dice)
    return hero, wolf, record, dice


def test_fires_burn_is_asked_and_deals_its_fire_after_the_hit(typed: Any) -> None:
    hero, wolf, record, dice = _hit("fire_giant", ["use:fires_burn"], typed)
    [asked] = [q for q in dice.asked if "Giant Ancestry" in q.prompt]
    assert asked.decider == ("character", str(hero.subject_id))
    assert "1d10 fire" in asked.prompt and "2 uses left" in asked.prompt
    assert dice.calls[-1] == "1d10"
    giant = json.loads(record.modifiers_json)["giant_ancestry"]
    assert (giant["result"], giant["uses_before"], giant["uses_after"]) == (
        "used",
        2,
        1,
    )
    assert giant["damage"]["taken"] == 5
    assert _counter(record.sheet_effects, hero)["expended"] == 1


def test_a_declined_benefit_rolls_nothing_and_keeps_the_use(typed: Any) -> None:
    hero, _, record, dice = _hit("fire_giant", ["keep"], typed)
    assert dice.calls == ["1d20", "1d4"]
    assert json.loads(record.modifiers_json)["giant_ancestry"]["result"] == "declined"
    assert _counter(record.sheet_effects, hero) is None


def test_frosts_chill_slows_the_target_until_the_goliaths_next_turn(
    typed: Any,
) -> None:
    hero, wolf, record, _ = _hit("frost_giant", ["use:frosts_chill"], typed)
    mine = [e for e in record.sheet_effects if e.subject_id == wolf.subject_id]
    slowed = with_effects(wolf, mine)
    [effect] = [
        e
        for e in slowed.stored.state.active_effects or ()
        if e.source.record_key == species_traits.GOLIATH
    ]
    assert effect.ends is not None and effect.ends.turn is not None
    assert effect.ends.turn.boundary == "start"
    assert effect.ends.turn.of.subject_id == hero.subject_id
    assert effect.source.record_key not in mastery.MASTERY_EFFECTS
    # The wolf's move is priced 10 feet slower (each Speed), not held, until
    # the start of the Goliath's next turn ends it.
    from afterworlds.pipeline.rpg.creature_moves import price_creature

    full, _ = price_creature(wolf)
    slow, _ = price_creature(slowed)
    assert (slow.walk_ft, slow.held) == (full.walk_ft - 10, None)
    ended = with_effects(
        slowed, mastery.expiring(slowed, "begin", mastery.reference(hero), 2)
    )
    assert price_creature(ended)[0].walk_ft == full.walk_ft
    # Untyped reduction: the move stays held, never priced at full Speed.
    assert species_traits.chill_ft(dataclasses.replace(slowed, index=_c27())) is None


def _chill(holder: Any, goliath: TurnCharacter) -> Any:
    """One expended Frost's Chill from *goliath* standing on *holder*."""
    found = species_traits.benefit(goliath)
    assert found is not None and found.option == "frosts_chill"
    chill = species_traits._bounded_effect  # noqa: SLF001
    return with_effects(holder, [chill(holder, goliath, None, found)])


def test_two_real_hits_chill_twice_and_spend_both_uses(typed: Any) -> None:
    """Two weapon hits, each answered with Frost's Chill, the second against
    the already chilled wolf: -20 ft, uses 2 -> 0, and the stacked state
    survives a round trip."""
    from afterworlds.models.dnd5e_state import CreatureState
    from afterworlds.pipeline.rpg.creature_moves import price_creature

    hero, wolf, first, _ = _hit("frost_giant", ["use:frosts_chill"], typed)
    full = price_creature(wolf)[0].walk_ft

    def landed(subject: Any, record: Any) -> Any:
        mine = [e for e in record.sheet_effects if e.subject_id == subject.subject_id]
        return with_effects(subject, mine)

    hero, wolf = landed(hero, first), landed(wolf, first)
    dice = Script([18, 3, 5], ["use:frosts_chill"])
    second = _resolve(hero, wolf, _swing(hero, wolf), dice)
    assert json.loads(second.modifiers_json)["giant_ancestry"]["uses_after"] == 0
    assert _counter(second.sheet_effects, hero)["expended"] == 2
    wolf = landed(wolf, second)
    assert species_traits.chill_ft(wolf) == 20
    assert price_creature(wolf)[0].walk_ft == full - 20
    again = CreatureState.model_validate_json(wolf.stored.state.model_dump_json())
    assert again == wolf.stored.state
    assert species_traits.hit_rider(landed(hero, second), wolf) is None  # none left


@pytest.mark.parametrize(("chills", "zero"), [(3, False), (4, True)])
def test_chills_that_reach_speed_0_lose_the_dodge_and_stop_a_move(
    typed: Any, chills: int, zero: bool
) -> None:
    """The Speed-0 readers see the stacked chills: Dodge's benefit is lost
    at Speed 0 (``dodge.lost``), and a mover with no Speed left can't keep
    going after an Opportunity Attack (``service._can_continue``)."""
    from afterworlds.pipeline.rpg import dodge
    from afterworlds.pipeline.rpg.service import _can_continue

    frost, held = _goliath(typed, "frost_giant"), _goliath(typed, "fire_giant")
    walk = max(int(s.feet or 0) for s in held.stored.state.speeds or ())
    assert walk == 35  # the Goliath's own Speed
    for _ in range(chills):
        held = _chill(held, frost)
    assert dodge.lost(held) is zero
    assert _can_continue(held) is not zero


def test_each_frosts_chill_reduces_cumulatively_to_a_floor_of_0(typed: Any) -> None:
    """Codex's SRD interpretation under standing guidance (not an Owner
    ruling): Frost's Chill prints no limit on repeats (character-origins.md),
    unlike the Slow mastery (equipment.md), and the no-combining rule is the
    spells' (spells.md): each expended reduction counts, Speed floored at 0."""
    from afterworlds.pipeline.rpg.creature_moves import price_creature

    hero, wolf = _goliath(typed, "frost_giant"), _wolf()
    full = price_creature(wolf)[0].walk_ft
    assert full == 40
    chilled = wolf
    for n in range(1, 6):  # 30, 20, 10, 0, then still 0
        chilled = _chill(chilled, hero)
        assert species_traits.chill_ft(chilled) == 10 * n
        slow = price_creature(chilled)[0]
        assert (slow.walk_ft, slow.held) == (max(0, full - 10 * n), None)


def test_two_goliaths_chills_each_end_on_their_own_goliaths_turn(typed: Any) -> None:
    from afterworlds.pipeline.rpg.creature_moves import price_creature

    a = _goliath(typed, "frost_giant")
    b = _goliath(typed, "frost_giant")
    wolf = _wolf()
    full = price_creature(wolf)[0].walk_ft
    both = _chill(_chill(wolf, a), b)
    assert price_creature(both)[0].walk_ft == full - 20
    # The start of A's next turn ends A's chill only; B's stands until B's.
    after_a = with_effects(
        both, mastery.expiring(both, "begin", mastery.reference(a), 2)
    )
    assert price_creature(after_a)[0].walk_ft == full - 10
    after_b = with_effects(
        after_a, mastery.expiring(after_a, "begin", mastery.reference(b), 2)
    )
    assert price_creature(after_b)[0].walk_ft == full
    assert species_traits.chill_ft(after_b) == 0


def _slow(holder: Any, wielder: Any) -> Any:
    """The Slow mastery's standing effect from *wielder* on *holder*, as a
    weapon hit records it (until the start of the wielder's next turn)."""
    return with_effects(
        holder, [mastery.new_effect(holder, "slow", wielder, "start", None)]
    )


def test_slow_and_each_chill_reduce_every_speed_and_recover_apart(
    typed: Any,
) -> None:
    """rules-glossary.md "Changes to Your Speeds": each special Speed changes
    equally (the Ape's Climb). Slow's typed 10 ft counts once, however many
    Slows stand (equipment.md: it "doesn't exceed 10 feet"), on top of each
    Frost's Chill (a separate reduction); each ends at its own source's turn."""
    from afterworlds.pipeline.rpg.creature_moves import price_creature
    from tests.pipeline.rpg.test_ac1_contributor_comparison import (
        _creature as creature,
    )

    frost, a, b = (_goliath(typed, g) for g in ("frost_giant",) * 3)
    ape = creature({"creature": "animals.ape", "hp": 60})
    full = price_creature(ape)[0]
    assert full.climb_ft > 0

    def cut(subject: Any) -> tuple[int, int, Any]:
        p = price_creature(subject)[0]
        return full.walk_ft - p.walk_ft, full.climb_ft - p.climb_ft, p.held

    chilled = _chill(ape, frost)
    assert cut(chilled) == (10, 10, None)
    merged = _slow(_slow(chilled, a), b)  # two wielders' Slows, one chill
    assert mastery.slow_ft(merged) == 10
    assert cut(merged) == (20, 20, None)
    # A's turn starts: A's Slow ends, B's still caps the Slow at 10.
    after_a = with_effects(
        merged, mastery.expiring(merged, "begin", mastery.reference(a), 2)
    )
    assert cut(after_a) == (20, 20, None)
    # B's turn starts: no Slow left; the chill stands until the Goliath's turn.
    after_b = with_effects(
        after_a, mastery.expiring(after_a, "begin", mastery.reference(b), 2)
    )
    assert (mastery.slow_ft(after_b), cut(after_b)) == (0, (10, 10, None))
    recovered = with_effects(
        after_b, mastery.expiring(after_b, "begin", mastery.reference(frost), 2)
    )
    assert cut(recovered) == (0, 0, None)


def test_an_untyped_slow_keeps_the_move_held(typed: Any) -> None:
    """A binding that types no Slow rule: the reduction is unknown, so the
    move stays held rather than priced at full Speed."""
    from afterworlds.pipeline.rpg.creature_moves import price_creature
    from afterworlds.pipeline.rpg.movement import EFFECT_HELD
    from tests.pipeline.rpg.c28_pending import without_families

    untyped = dataclasses.replace(
        _wolf(), index=without_families(selected_index(), "mastery_effect")
    )
    slowed = _slow(untyped, _goliath(typed, "frost_giant"))
    assert mastery.slow_ft(slowed) is None
    assert price_creature(slowed)[0].held == EFFECT_HELD


def test_frosts_chill_slows_a_chilled_character_on_the_map(typed: Any) -> None:
    from afterworlds.pipeline.rpg.spatial_turn import price_character

    hero = _goliath(typed, "frost_giant")
    other = _goliath(typed, "fire_giant")
    found = species_traits.benefit(hero)
    assert found is not None
    chill = species_traits._bounded_effect(other, hero, None, found)  # noqa: SLF001
    full, slow = price_character(other), price_character(with_effects(other, [chill]))
    assert full is not None and slow is not None
    assert (slow[0].walk_ft, slow[0].held) == (full[0].walk_ft - 10, full[0].held)


def test_uses_follow_the_proficiency_bonus_and_return_on_a_long_rest(
    typed: Any,
) -> None:
    hero = _goliath(typed, "fire_giant", level=5, sub="classes.fighter.champion")
    found = species_traits.uses(typed, hero.stored.state, GA)
    assert found is not None and found.maximum == 3  # Proficiency Bonus 3
    spent = species_traits.counter(hero.stored.state, found).model_copy(
        update={"expended": 3}
    )
    long = species_traits.rest_reset(typed, spent, RestKind.LONG_REST)
    short = species_traits.rest_reset(typed, spent, RestKind.SHORT_REST)
    assert long is not None and long[0] is not None and long[0].expended == 0
    assert short is not None and short[0] is None


def test_hills_tumble_is_not_offered_against_a_huge_target(typed: Any) -> None:
    from tests.pipeline.rpg.test_ac1_contributor_comparison import (
        _creature as creature,
    )

    hill = _goliath(typed, "hill_giant")
    assert species_traits.hit_rider(hill, _wolf()) is not None  # Medium
    elephant = creature({"creature": "animals.elephant", "hp": 60})
    assert species_traits.hit_rider(hill, elephant) is None  # Huge


def test_hills_tumble_knocks_a_large_or_smaller_target_prone(typed: Any) -> None:
    _, wolf, record, dice = _hit("hill_giant", ["use:hills_tumble"], typed)
    assert dice.calls == ["1d20", "1d4"]  # no die of its own
    mine = [e for e in record.sheet_effects if e.subject_id == wolf.subject_id]
    prone = with_effects(wolf, mine).stored.state.conditions or ()
    assert any(c.condition is ConditionKind.PRONE for c in prone)


def test_a_hidden_heros_hit_asks_nothing_and_applies_nothing(typed: Any) -> None:
    hero, wolf = _goliath(typed, "fire_giant"), _wolf()
    hidden = _swing(hero, wolf).model_copy(update={"visibility": RollVisibility.HIDDEN})
    dice = Script([18, 3], ["use:fires_burn"])
    record = _resolve(hero, wolf, hidden, dice)
    assert json.loads(record.modifiers_json)["giant_ancestry"]["result"] == (
        "hidden_not_asked"
    )
    assert dice.answers == ["use:fires_burn"]  # never asked


def test_no_use_left_offers_nothing(typed: Any) -> None:
    hero = _goliath(typed, "fire_giant")
    found = species_traits.uses(typed, hero.stored.state, GA)
    assert found is not None and found.maximum == 2
    spent = species_traits.counter(hero.stored.state, found).model_copy(
        update={"expended": 2}
    )
    state = hero.stored.state.model_copy(update={"usage_counters": (spent,)})
    hero = dataclasses.replace(
        hero, stored=dataclasses.replace(hero.stored, state=state)
    )
    assert species_traits.hit_rider(hero, _wolf()) is None


# ---------------------------------------------------------------------------
# Stone's Endurance on a creature attack's hit
# ---------------------------------------------------------------------------


class _StoneTable(_Table):
    def decide(self, request: Any) -> str | None:
        if hit_defense.STONE not in request.source_refs:
            return None
        self.asked.append(request)
        return self.answers.pop(0)


def test_stones_endurance_reduces_a_creature_hit_and_spends_a_use(
    typed: Any,
) -> None:
    hero, wolf = _goliath(typed, "stone_giant"), _creature()
    take = f"take:{hit_defense.STONE}"
    # The bite's die shows 5 (5 + 2 = 7); Stone's 1d12 shows 1.
    table = _StoneTable((take,), (19,), damage=5, faces={"1d12": 1})
    [record] = _play(hero, [_attack(wolf, hero, sees=None)], table, wolf)
    assert (
        len(table.asked) == 1 and "Stone's Endurance" in table.asked[0].options[0].label
    )
    con = hit_defense._modifier(hero, AbilityScore.CONSTITUTION)  # noqa: SLF001
    assert 7 - (1 + con) > 0
    assert _hp(record, hero) == 60 - (7 - (1 + con))
    defense = json.loads(record.modifiers_json)["hit_defense"]
    assert defense["giant_ancestry"]["uses_after"] == 1
    assert record.reactions_taken[0].subject_id == hero.subject_id


@pytest.mark.parametrize("spent", [False, True])
def test_stones_endurance_is_not_offered_with_its_reaction_spent(
    typed: Any, spent: bool
) -> None:
    hero, wolf = _goliath(typed, "stone_giant"), _creature()
    attack = _attack(wolf, hero, sees=None)
    with species_traits.hit_route(attack):
        found = hit_defense.plan(
            attack,
            hero,
            {},
            melee=True,
            reaction_spent=spent,
            damage_types=[DamageType.PIERCING],
        )
    assert (found is None) is spent


def test_stones_endurance_is_held_on_any_other_damage(typed: Any) -> None:
    hero = _goliath(typed, "stone_giant")
    with pytest.raises(AdjudicationRefusal, match="giant_ancestry"):
        refuse_damage_contributors(hero, DamageType.FIRE)
    attack = _attack(_creature(), hero, sees=None)
    with species_traits.hit_route(attack):
        refuse_damage_contributors(hero, DamageType.FIRE)  # offered on the hit


def test_storms_thunder_off_the_hit_and_the_c27_stone_stay_held(typed: Any) -> None:
    from afterworlds.pipeline.rpg.damage import preflight

    storm = _goliath(typed, "storm_giant")
    with pytest.raises(AdjudicationRefusal, match="giant_ancestry"):
        preflight(storm, DamageType.FIRE, reaction_spent=False)
    with species_traits.hit_route(_attack(_creature(), storm, sees=None)):
        preflight(storm, DamageType.FIRE, reaction_spent=False)  # offered on the hit
    c27 = _goliath(_c27(), "storm_giant")
    c27_route = species_traits.hit_route(_attack(_creature(), c27, sees=None))
    with c27_route, pytest.raises(AdjudicationRefusal, match="giant_ancestry"):
        preflight(c27, DamageType.FIRE, reaction_spent=False)
    stone = _goliath(_c27(), "stone_giant")
    route = species_traits.hit_route(_attack(_creature(), stone, sees=None))
    with route, pytest.raises(AdjudicationRefusal, match="giant_ancestry"):
        refuse_damage_contributors(stone, DamageType.FIRE)


# ---------------------------------------------------------------------------
# Storm's Thunder on a creature attack's hit
# ---------------------------------------------------------------------------

_STORM_REF = f"{species_traits.GOLIATH}/giant_ancestry"


class _StormTable(_Table):
    def decide(self, request: Any) -> str | None:
        if _STORM_REF not in request.source_refs:
            return None
        self.asked.append(request)
        return self.answers.pop(0)


def _storm(answer: str) -> tuple[Any, Any, Any, _StormTable]:
    hero, wolf = _goliath(_typed(), "storm_giant"), _creature()
    # Every damage die shows 5; Storm's 1d8 shows 3.
    table = _StormTable((answer,), (19,), damage=5, faces={"1d8": 3})
    [record] = _play(hero, [_attack(wolf, hero, sees=None)], table, wolf)
    return hero, wolf, record, table


def test_storms_thunder_answers_the_hit_with_thunder_to_the_attacker() -> None:
    hero, wolf, record, table = _storm("use:storms_thunder")
    [asked] = table.asked
    assert asked.decider == ("character", str(hero.subject_id))
    assert "Storm's Thunder" in asked.prompt and "2 uses left" in asked.prompt
    hp = wolf.stored.state.hit_points
    assert hp is not None and _hp(record, wolf) == hp.current - 3
    storm = json.loads(record.modifiers_json)["storms_thunder"]
    assert (storm["result"], storm["uses_after"]) == ("used", 1)
    assert storm["damage"]["taken"] == 3
    assert _counter(record.sheet_effects, hero)["expended"] == 1
    assert [r.subject_id for r in record.reactions_taken] == [hero.subject_id]


def test_a_declined_storms_thunder_deals_nothing_and_keeps_the_reaction() -> None:
    hero, wolf, record, table = _storm("keep")
    assert len(table.asked) == 1
    assert _hp(record, wolf) is None
    assert _counter(record.sheet_effects, hero) is None
    assert record.reactions_taken == ()
    assert json.loads(record.modifiers_json)["storms_thunder"]["result"] == ("declined")


def test_storms_thunder_needs_the_attackers_distance_before_any_die(
    typed: Any,
) -> None:
    from types import SimpleNamespace

    found = species_traits.benefit(_goliath(typed, "storm_giant"))
    assert found is not None
    near = SimpleNamespace(target_within_5_feet=True, range="beyond_long_range")
    reach = SimpleNamespace(target_within_5_feet=None, range="within_reach")
    far = SimpleNamespace(target_within_5_feet=None, range="within_normal_range")
    bow = SimpleNamespace(reach_ft=None, normal_range_ft=80, long_range_ft=320)
    assert species_traits._within(found, near, bow) is True  # noqa: SLF001
    assert species_traits._within(found, reach, SimpleNamespace(reach_ft=10))
    assert species_traits._within(found, far, bow) is None  # noqa: SLF001


def test_storms_thunder_is_not_offered_with_its_reaction_spent(typed: Any) -> None:
    hero, wolf = _goliath(typed, "storm_giant"), _creature()
    attack = _attack(wolf, hero, sees=None)
    sel = attack.creature_attack
    with species_traits.hit_route(attack):
        assert (
            species_traits.storm_plan(
                hero, wolf, None, sel, {}, hero, reaction_spent=True
            )
            is None
        )


# ---------------------------------------------------------------------------
# Stonecunning
# ---------------------------------------------------------------------------


def _dwarf(index: Any) -> TurnCharacter:
    made = _character({"cls": "classes.fighter", "level": 1, "species": "dwarf"})
    return dataclasses.replace(made, index=index)


def _stonecunning(step: str = "start") -> RollProposal:
    return RollProposal(
        check_label="Stonecunning",
        subsystem_tag="feature",
        visibility=RollVisibility.SHOWN,
        operation="species_trait",
        species_trait="stonecunning",
        species_trait_step=step,  # type: ignore[arg-type]
    )


def test_stonecunning_on_the_selected_release_refuses_by_name() -> None:
    from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter

    dwarf = _dwarf(_c27())
    with pytest.raises(AdjudicationRefusal, match="types no activation and limited"):
        D20RulesSystemAdapter().resolve_roll(
            _stonecunning(),
            dwarf,
            None,
            Script([]),
            gm_cheating=False,
            subjects={},
            coordination=_turn(dwarf),
        )


def test_stonecunning_starts_and_stands(typed: Any) -> None:
    from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter

    index = typed
    dwarf = _dwarf(index)
    record = D20RulesSystemAdapter().resolve_roll(
        _stonecunning(),
        dwarf,
        None,
        Script([]),
        gm_cheating=False,
        subjects={},
        coordination=_turn(dwarf),
    )
    provenance = json.loads(record.modifiers_json)
    assert (provenance["sense"], provenance["sense_range_ft"]) == ("tremorsense", 60)
    assert [u.key for u in economy.costs(_stonecunning(), dwarf, {}, _turn(dwarf))] == [
        economy.BONUS_ACTION
    ]
    sensing = with_effects(dwarf, list(record.sheet_effects))
    effect = species_traits.standing(sensing, STONECUNNING)
    assert effect is not None and effect.elapsed_seconds == 0
    # It changes no executed roll: no contributor hold reads it.
    assert mastery.other_effects(sensing) == ()
    with pytest.raises(AdjudicationRefusal, match="not ended at will"):
        species_traits.prepare(_stonecunning("end"), sensing)
    # Persisted shapes survive a round trip and the sheet's validation.
    state = Dnd5eCharacterState.model_validate_json(
        sensing.stored.state.model_dump_json()
    )
    before = validation.validate_character(index, dwarf.stored.state)
    assert validation.validate_character(index, state) == before
    counter = next(
        c for c in state.usage_counters or () if c.counter_id.endswith("stonecunning")
    )
    regained = species_traits.rest_reset(index, counter, RestKind.LONG_REST)
    assert regained is not None and regained[0] is not None
    assert regained[0].expended == 0
