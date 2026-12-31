"""Second-Story Work's Jumper (CRD Issue 15d, #231 M2, ``classes.md``:7074):
"You can determine your jump distance using your Dexterity rather than your
Strength." Movement prices every jump from ``MoverProfile.strength``; with
the selected release's (C28) ``ability_substitution`` (read by family name,
never a product fallback) a Thief 3 jumps on the better of the two scores,
since the substitution is optional and a shorter jump is always open. With
the fact removed in memory the move is held by name, never priced silently
from Strength."""

from __future__ import annotations

from dataclasses import replace

from afterworlds.ingestion.mechanical.representation import AbilitySubstitutionFact
from afterworlds.pipeline.rpg.recovery import typed_facts
from afterworlds.pipeline.rpg.spatial_turn import JUMPER, price_character
from afterworlds.pipeline.rpg.vision import _v
from tests.pipeline.rpg.c28_pending import _entries, without_families
from tests.pipeline.rpg.test_rage import selected_index
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.builders import complete_character


def _thief(index: object, level: int = 3, *, dexterity: int = 18) -> object:
    state = complete_character(
        index,  # type: ignore[arg-type]
        "classes.rogue",
        level,
        subclass="classes.rogue.thief",
    )
    assert state.ability_scores is not None
    scores = state.ability_scores.model_copy(
        update={"strength": 10, "dexterity": dexterity}
    )
    return srd_character(
        state.model_copy(update={"ability_scores": scores}),
        index=index,  # type: ignore[arg-type]
    )


def test_the_selected_release_types_it_as_the_candidate() -> None:
    [payload] = [
        e["fact"] for e in _entries() if (e["record_key"], e["component_key"]) == JUMPER
    ]
    (f,) = typed_facts(selected_index(), *JUMPER, AbilitySubstitutionFact)
    assert (
        _v(f.from_ability),
        _v(f.to_ability),
        [_v(r) for r in f.rolls],
        f.optional,
        f.while_gate,
    ) == (
        payload["from_ability"],
        payload["to_ability"],
        payload["rolls"],
        payload["optional"],
        payload["while_gate"],
    )


def test_a_thief_3_jumps_on_dexterity_with_the_typed_fact() -> None:
    priced = price_character(_thief(selected_index()))  # type: ignore[arg-type]
    assert priced is not None
    profile, _ = priced
    assert profile.held is None
    assert profile.strength == 18  # long jump 18 ft running, high jump 3 + 4


def test_the_better_score_is_kept_when_strength_is_higher() -> None:
    priced = price_character(_thief(selected_index(), dexterity=8))  # type: ignore[arg-type]
    assert priced is not None and priced[0].strength == 10


def test_before_level_3_strength_prices_the_jump() -> None:
    priced = price_character(_thief(selected_index(), level=2))  # type: ignore[arg-type]
    assert priced is not None and priced[0].strength == 10


def test_without_the_typed_fact_the_move_is_held_by_name() -> None:
    untyped = without_families(selected_index(), "ability_substitution")
    priced = price_character(_thief(untyped))  # type: ignore[arg-type]
    assert priced is not None
    assert priced[0].held is not None and "Jumper" in priced[0].held


def test_a_non_thief_is_untouched() -> None:
    hero = srd_character(index=selected_index())
    untyped = without_families(selected_index(), "ability_substitution")
    plain = price_character(replace(hero, index=untyped))
    jumper = price_character(hero)
    assert plain is not None and jumper is not None
    assert plain[0].strength == jumper[0].strength and jumper[0].held is None
