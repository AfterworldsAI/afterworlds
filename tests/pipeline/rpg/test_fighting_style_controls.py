"""CRD Issue 15d (#231 M1) — negative controls for the Fighting Style feats.

The positives play on the selected C26 (``test_fighting_style_play.py``).
These controls change that binding on purpose: :func:`untyped_index` is the
selected release with C26's style facts removed (C25 as recorded), and a
rewritten fact is a shape C26 does not record. Applicable cases refuse by
name before any die; inapplicable ones play.
"""

from __future__ import annotations

import dataclasses
import functools
import json
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import (
    ArmorCategory,
    ComponentReference,
    RangeClass,
    WeaponProperty,
)
from afterworlds.pipeline.rpg import defense, grants
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.holdings import ItemInstance
from tests.pipeline.rpg.test_creature_attacks import _bite
from tests.pipeline.rpg.test_creature_attacks import _resolve as _resolve_bite
from tests.pipeline.rpg.test_fighting_style_play import (
    _BINDING,
    _C26,
    ARCHERY,
    ARROWS,
    CHAIN_MAIL,
    CLUB,
    CONTRACT,
    DAGGER,
    DEFENSE,
    GREATSWORD,
    GWF,
    LONGBOW,
    LONGSWORD,
    PRINTED,
    SHIELD,
    TWF,
    _facts,
    _fighter,
    _key,
    _provenance,
    _shot,
    c26_index,
)
from tests.pipeline.rpg.test_masteries import _actor_turn_service
from tests.pipeline.rpg.test_rage import _with_facts
from tests.pipeline.rpg.test_weapon_attacks import (
    _creature,
    _dice,
    _proposal,
    _refused,
    _run,
    hands_for,
)
from tests.services.dnd5e_state.builders import real_index


@functools.cache
def untyped_index() -> AuthorityIndex:
    """The selected release without C26's style facts (C25 as recorded)."""
    index = real_index()
    kinds = tuple({type(f) for f in _C26.values()})
    return _with_facts(  # type: ignore[no-any-return]
        {
            at: tuple(f for f in _facts(index, at) if not isinstance(f, kinds))
            for at in _C26
        },
        index,
    )


@pytest.fixture
def untyped(monkeypatch: pytest.MonkeyPatch) -> AuthorityIndex:
    """Characters are built on the untyped binding for this test."""
    index = untyped_index()
    monkeypatch.setitem(_BINDING, "index", index)
    return index


def test_the_untyped_binding_types_no_style_fact() -> None:
    untyped = untyped_index()
    assert untyped.binding == c26_index().binding
    for at, fact in _C26.items():
        assert not any(type(f) is type(fact) for f in _facts(untyped, at))


@pytest.mark.parametrize("feat", sorted(PRINTED))
def test_an_untyped_binding_reads_no_style_value(feat: str) -> None:
    assert grants._style_typed(untyped_index(), feat) is None


@pytest.mark.parametrize(
    ("feat", "change"),
    [
        (ARCHERY, {"range_class": RangeClass.MELEE}),
        (DEFENSE, {"while_wearing": (ArmorCategory.HEAVY,)}),
        (GWF, {"faces_at_most": 1}),
        (GWF, {"held_with_two_hands": False}),
        (GWF, {"weapon_properties_any_of": (WeaponProperty.TWO_HANDED,)}),
        (TWF, {"of": ComponentReference(record_key="x", component_key="light")}),
    ],
    ids=[
        "archery-melee",
        "defense-heavy-only",
        "gwf-faces",
        "gwf-hands",
        "gwf-props",
        "twf-of",
    ],
)
def test_a_typed_style_of_another_shape_refuses_naming_it(
    feat: str, change: dict[str, Any]
) -> None:
    fact = dataclasses.replace(CONTRACT[feat], **change)
    index = _with_facts({(feat, feat.removeprefix("feats.")): (fact,)}, c26_index())
    with pytest.raises(AdjudicationRefusal) as caught:
        grants._style_typed(index, feat)
    assert caught.value.kind is RefusalKind.MISSING_AUTHORITY
    assert feat in caught.value.detail


@pytest.mark.parametrize(
    ("feat", "weapon", "facts"),
    [
        (ARCHERY, LONGBOW, None),
        (GWF, GREATSWORD, {}),
        (GWF, LONGSWORD, {"two_handed": True}),
    ],
    ids=["archery-longbow", "gwf-greatsword", "gwf-versatile-two-hands"],
)
def test_on_c25_an_applicable_style_refuses_naming_it_before_any_die(
    untyped: AuthorityIndex,
    feat: str,
    weapon: ItemInstance,
    facts: dict[str, Any] | None,
) -> None:
    wolf = _creature(hp=40)
    fighter = _fighter(feat, items=(weapon, ARROWS))
    proposal = (
        _shot(fighter, wolf)
        if facts is None
        else _proposal(wolf, weapon, hands=hands_for(weapon, **facts), **facts)
    )
    refusal = _refused(RefusalKind.MISSING_AUTHORITY, fighter, wolf, proposal)
    assert feat in refusal.detail


@pytest.mark.parametrize(
    ("feat", "weapon", "facts"),
    [
        (ARCHERY, CLUB, {}),
        (ARCHERY, DAGGER, {"thrown": True, "range": "within_normal_range"}),
        (GWF, LONGSWORD, {}),
        (GWF, CLUB, {}),
        (TWF, CLUB, {}),
        (DEFENSE, CLUB, {}),
    ],
    ids=[
        "archery-melee",
        "archery-thrown-melee-weapon",
        "gwf-versatile-one-hand",
        "gwf-one-handed-weapon",
        "twf-ordinary-attack",
        "defense-attacking",
    ],
)
def test_on_c25_an_inapplicable_style_never_blocks_the_attack(
    untyped: AuthorityIndex,
    feat: str,
    weapon: ItemInstance,
    facts: dict[str, Any],
) -> None:
    wolf = _creature(hp=40)
    if facts.get("thrown"):
        facts = {**facts, "ability": "dexterity", "hostiles_within_5_feet": ()}
    record = _run(
        _fighter(feat, items=(weapon,)),
        wolf,
        _proposal(wolf, weapon, **facts),
        _dice((15,), (1,)),
    )
    assert record.outcome == "success"
    provenance = _provenance(record)
    assert "fighting_styles" not in provenance and "damage_counted" not in provenance


def test_on_c25_defense_refuses_only_an_armored_target(untyped: AuthorityIndex) -> None:
    wolf = _creature()
    unarmored = _fighter(DEFENSE, items=(SHIELD,))
    assert "defense" not in defense.armor_class(unarmored).breakdown
    armored = _fighter(DEFENSE, items=(CHAIN_MAIL,))
    with pytest.raises(AdjudicationRefusal) as caught:
        defense.armor_class(armored)
    assert caught.value.kind is RefusalKind.MISSING_AUTHORITY
    assert DEFENSE in caught.value.detail
    # Off-turn: the wolf's bite against the armored holder refuses before a die.
    dice = _dice((15,), (3,))
    with pytest.raises(AdjudicationRefusal):
        _resolve_bite(_bite(wolf, armored), armored, {_key(wolf): wolf}, dice)
    dice.roll.assert_not_called()


def test_on_c25_two_weapon_fighting_with_the_modifier_already_in_plays(
    untyped: AuthorityIndex,
) -> None:
    """With Str -1 the Light extra attack already adds it: nothing to apply,
    so a binding that types no style plays it."""
    hands = hands_for(CLUB, DAGGER)
    wolf = _creature(hp=60)
    fighter = _fighter(TWF, items=(CLUB, DAGGER))
    result, _ = _actor_turn_service(
        fighter,
        [wolf],
        _proposal(wolf, CLUB, hands=hands),
        _proposal(wolf, DAGGER, extra="light", ability="strength", hands=hands),
    )
    second = json.loads(result.proposals[1].modifiers_json)
    assert second["damage"]["rolled"] == 3 - 1
    assert "fighting_styles" not in second
