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
from afterworlds.models.dnd5e_state import Dnd5eCharacterState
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


def _goliath(index: Any, giant: str, **spec: Any) -> TurnCharacter:
    made = _character(
        {
            # Level 2: no subclass to record; Proficiency Bonus 2 (two uses).
            "cls": "classes.fighter",
            "level": 2,
            "species": "goliath",
            "choose": ["giant_ancestry", giant],
            "items": ["equipment.weapons.club"],
            **spec,
        }
    )
    hp = made.stored.state.hit_points
    assert hp is not None
    fresh = hp.model_copy(update={"current": 60, "maximum": 60})
    made = dataclasses.replace(
        made,
        stored=dataclasses.replace(
            made.stored,
            state=made.stored.state.model_copy(update={"hit_points": fresh}),
        ),
    )
    return dataclasses.replace(made, index=index)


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
    # Its Speed reduction is not executed by the mapper: the wolf's moves
    # are held (as the Slow mastery's), never priced at full Speed.
    assert effect.source.record_key not in mastery.MASTERY_EFFECTS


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
