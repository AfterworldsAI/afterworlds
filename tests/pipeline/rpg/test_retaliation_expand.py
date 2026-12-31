"""#231 M2: a Retaliation's Unarmed Strike ways are added by the engine
(``retaliation.expand``), so a legal offer fits the per-Turn proposal bound.

The GameMaster offers each melee weapon in hand (or, holding none, one
Unarmed Strike); the engine adds every typed Unarmed Strike way the group
leaves out, after the raw bound and before any check or die. The expanded
group is checked and resolved as an explicit one: one question, one way
resolves, the Reaction spent once. The end-to-end Turn, the raw bound and a
resume are ``tests/pipeline/orchestrator/test_retaliation_turn``'s.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from afterworlds.models.rpg import RollProposal
from afterworlds.pipeline.rpg import retaliation
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.service import load_adjudication_prompt
from afterworlds.services.dnd5e_state.turn import TurnCharacter, TurnCreature
from tests.pipeline.rpg.test_creature_attacks import _bite
from tests.pipeline.rpg.test_grapple import untyped
from tests.pipeline.rpg.test_retaliation import (
    ASKED,
    HANDAXE,
    UNARMED,
    _berserker,
    _offer,
    _offers,
    _play,
    _refusal,
    _Table,
    typed_index,
)
from tests.pipeline.rpg.test_weapon_attacks import CLUB, _creature, hands_for

#: The added ways, in order, after the GameMaster's Club.
WAYS = [
    ("damage_option", None),
    ("shove_option", "push"),
    ("shove_option", "prone"),
    ("grapple_option", None),
]


def _seed(
    hero: TurnCharacter,
    wolf: TurnCreature,
    *weapons: Any,
    save: str | None = "dexterity",
) -> list[RollProposal]:
    """The GameMaster's offers: each weapon (the Club by default), with the
    judgment's ``target_save``."""
    held = weapons or (CLUB,)
    offers = [_offer(hero, wolf, w, hands=hands_for(*held)) for w in held]
    return [
        o.model_copy(
            update={
                "retaliation": o.retaliation.model_copy(  # type: ignore[union-attr]
                    update={"target_save": save}
                )
            }
        )
        for o in offers
    ]


def _ways(proposals: list[RollProposal]) -> list[tuple[Any, ...]]:
    return [
        (w.weapon_item_id, w.unarmed_strike, w.shove_outcome, w.push_ft, w.save_ability)
        for w in (p.weapon_attack for p in proposals)
        if w is not None
    ]


def test_a_weapon_offer_gains_every_typed_unarmed_strike_way() -> None:
    hero, wolf = _berserker(), _creature(hp=40)
    bite = _bite(wolf, hero)
    [club] = _seed(hero, wolf)
    expanded = retaliation.expand([bite, club], hero)
    assert expanded[:2] == [bite, club]
    assert _ways(expanded[2:]) == [
        (None, "damage_option", None, None, None),
        (None, "shove_option", "push", 5, "dexterity"),
        (None, "shove_option", "prone", None, "dexterity"),
        (None, "grapple_option", None, None, "dexterity"),
    ]
    sel = club.weapon_attack
    assert sel is not None
    for added in expanded[2:]:
        # One trigger, one judgment, visibility and scene.
        assert added.reaction_to == club.reaction_to
        assert added.retaliation == club.retaliation
        assert added.visibility is club.visibility
        w = added.weapon_attack
        assert w is not None
        assert (w.target, w.range, w.hands) == (sel.target, sel.range, sel.hands)
        assert not (w.mastery or w.two_handed or w.knock_out or w.extra)
    # Idempotent: a complete group is returned unchanged.
    assert retaliation.expand(expanded, hero) == expanded


def test_an_explicit_complete_offer_is_unchanged() -> None:
    """Offering every way yourself is still accepted, as before."""
    hero, wolf = _berserker(), _creature(hp=40)
    explicit = [_bite(wolf, hero), *_offers(hero, wolf)]
    assert retaliation.expand(explicit, hero) == explicit


def test_a_shove_or_grapple_needs_the_creatures_stated_save() -> None:
    hero, wolf = _berserker(), _creature(hp=40)
    with pytest.raises(AdjudicationRefusal) as caught:
        retaliation.expand([_bite(wolf, hero), *_seed(hero, wolf, save=None)], hero)
    assert caught.value.kind is RefusalKind.MISSING_STATE
    assert "target_save" in caught.value.detail


def test_with_no_hand_free_no_grapple_is_added() -> None:
    hero, wolf = _berserker(items=(CLUB, HANDAXE)), _creature(hp=40)
    seed = _seed(hero, wolf, CLUB, HANDAXE)
    expanded = retaliation.expand([_bite(wolf, hero), *seed], hero)
    assert [w[1:3] for w in _ways(expanded[3:])] == WAYS[:3]


def test_where_shove_and_grapple_are_untyped_only_damage_is_added() -> None:
    """C27's shape: the Damage option is added and no save is needed."""
    index = untyped(
        (UNARMED, "shove_option"), (UNARMED, "grapple_option"), base=typed_index()
    )
    hero, wolf = _berserker(index), _creature(hp=40)
    expanded = retaliation.expand(
        [_bite(wolf, hero), *_seed(hero, wolf, save=None)], hero
    )
    assert [w[1:3] for w in _ways(expanded[2:])] == WAYS[:1]
    request = retaliation.request(hero, ["your club", "an Unarmed Strike (damage)"])
    assert request.prompt == retaliation.ASKED + retaliation.UNTYPED_WAYS


def test_against_a_target_too_large_to_shove_or_grapple_only_damage_is_a_way() -> None:
    """Shove and Grapple reach a target at most one size larger (typed
    limit): against a Huge elephant a Medium Berserker's only Unarmed Strike
    way is Damage, so none other is added, no save is needed, and the
    group's check requires none; against the Medium wolf all are required."""
    hero = _berserker()
    elephant, wolf = _creature("animals.elephant", hp=76), _creature(hp=40)
    [club] = _seed(hero, elephant, save=None)
    expanded = retaliation.expand([club], hero, lambda _ref: elephant)
    assert [w[1:3] for w in _ways(expanded[1:])] == WAYS[:1]
    selections = [p.weapon_attack for p in expanded]
    assert retaliation._incomplete(hero, selections, elephant) is None
    missing = retaliation._incomplete(hero, selections, wolf)
    assert missing is not None and "shove_option, push" in missing


def test_a_later_offer_of_a_group_is_never_copied_twice() -> None:
    """A group whose first offer is skipped (another actor's) is expanded
    from the offer reached, never re-adding the one before it."""
    hero, wolf = _berserker(), _creature(hp=40)
    [club] = _seed(hero, wolf)
    skipped = club.model_copy(update={"actor": club.weapon_attack.target})  # type: ignore[union-attr]
    expanded = retaliation.expand([_bite(wolf, hero), skipped, club], hero)
    assert expanded[:3] == [_bite(wolf, hero), skipped, club]
    assert expanded.count(club) == 1 and expanded.count(skipped) == 1
    assert len(expanded) == 3 + len(WAYS)


def test_only_the_heros_retaliation_groups_expand() -> None:
    wolf = _creature(hp=40)
    nine = _berserker(level=9)  # no Retaliation yet
    seed = [_bite(wolf, nine), *_seed(nine, wolf)]
    assert retaliation.expand(seed, nine) == seed
    hero = _berserker()
    [club] = _seed(hero, wolf)
    other = club.model_copy(update={"actor": club.weapon_attack.target})  # type: ignore[union-attr]
    assert retaliation.expand([_bite(wolf, hero), other], hero) == [
        _bite(wolf, hero),
        other,
    ]


def test_a_duplicated_way_is_still_refused_before_any_die() -> None:
    hero, wolf = _berserker(), _creature(hp=40)
    [club] = _seed(hero, wolf)
    damage = _offer(hero, wolf, None, hands=hands_for(CLUB)).model_copy(
        update={"retaliation": club.retaliation}  # one judgment, as required
    )
    twice = [_bite(wolf, hero), club, damage, damage]
    caught = _refusal(hero, retaliation.expand(twice, hero), wolf)
    assert caught.kind is RefusalKind.INVALID_SELECTION
    assert "each way to strike back once" in caught.detail


@pytest.mark.parametrize("taken", range(5))
def test_the_player_takes_one_way_and_only_it_resolves(taken: int) -> None:
    """Each of the five ways (the Club, the added Damage, push, prone and
    Grapple) is the player's; the chosen one alone resolves, the Reaction is
    spent once, and every other way records ``not_chosen``."""
    hero, wolf = _berserker(), _creature(hp=40)
    answer = f"{retaliation.TAKE}:{taken}"
    expanded = retaliation.expand([_bite(wolf, hero), *_seed(hero, wolf)], hero)
    dice = _Table((answer,), (19, 15, 15, 15, 15, 15))
    bite, *ways = _play(hero, expanded, dice, wolf)
    assert json.loads(bite.modifiers_json)["hit"] is True
    [asked] = dice.asked
    assert [o.option_id for o in asked.options] == ASKED
    assert retaliation.UNTYPED_WAYS not in asked.prompt
    spent = [w for w in ways if w.reaction is not None and w.reaction.taken]
    assert len(spent) == 1 and spent[0] is ways[taken]
    for i, w in enumerate(ways):
        p = json.loads(w.modifiers_json)
        if i != taken:
            assert (p["retaliation"], p["choice"]) == ("not_chosen", answer)
        else:
            assert p["retaliation"]["choice"] == answer


def test_a_stored_question_with_the_earlier_wording_still_replays() -> None:
    asked = retaliation.ASKED
    assert retaliation.reproduces(asked + retaliation.UNTYPED_WAYS, asked)
    assert retaliation.reproduces(asked, asked)
    assert not retaliation.reproduces(asked, asked + retaliation.UNTYPED_WAYS)
    assert not retaliation.reproduces("Something else?", asked)


def test_the_prompt_contract_tells_the_gamemaster_the_engine_adds_the_ways() -> None:
    prompt = " ".join(load_adjudication_prompt().split())
    # v57 stays in the version history under v58 (#231 M2 AC3).
    assert "; v57 (CRD Issue 15d, #231 M2 Retaliation offers" in prompt
    for text in (
        "The engine adds every Unarmed Strike way you leave out",
        "they are not among your five proposals",
        "`target_save`, the creature's own choice of `strength` or `dexterity`",
    ):
        assert text in prompt, text
    assert "Grapple and Shove can't be offered yet" not in prompt


def test_the_live_tool_schema_admits_the_stated_save() -> None:
    """The provider sees only the hand-written tool schema; pydantic alone admitting
    target_save would leave the live GameMaster unable to state it."""
    from afterworlds.pipeline.rpg.caller import PRODUCE_ADJUDICATION_PROPOSALS_TOOL_SPEC

    text = json.dumps(PRODUCE_ADJUDICATION_PROPOSALS_TOOL_SPEC)
    assert '"target_save": {"enum": ["strength", "dexterity", null]}' in text
    assert "the engine adds the Unarmed Strike ways you leave out" in text
