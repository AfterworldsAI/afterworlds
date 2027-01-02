"""#231 M2 Vale transcript: the Writer's line for the acting character's own
hit after Uncanny Dodge or Deflect Attacks. The damage the attack rolled and
what the Reaction took off are told; never "rolled 0" for a hit the
Reaction cancelled. A decline, a hidden attack and another character's
defended hit are unchanged (the hidden one tells nothing)."""

from __future__ import annotations

import json

from afterworlds.pipeline.rpg import hit_defense
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from tests.pipeline.rpg.test_m2_hit_defense import (
    DA,
    UD,
    _attack,
    _companion,
    _hero,
    _monk,
    _rogue,
    _Table,
)
from tests.pipeline.rpg.test_retaliation import _encounter, _play
from tests.pipeline.rpg.test_weapon_attacks import _creature


def _told(record: object, actor: object) -> str:
    return D20RulesSystemAdapter().to_writer_view(record, actor).player_facing_summary  # type: ignore[arg-type]


def test_deflect_attacks_to_zero_tells_the_roll_and_the_reduction() -> None:
    hero, wolf = _monk(), _creature()
    table = _Table((f"take:{DA}", hit_defense.NO_REDIRECT), (19,), damage=5)
    [record] = _play(hero, [_attack(wolf, hero, redirect=(wolf,))], table, wolf)
    defense = json.loads(record.modifiers_json)["hit_defense"]
    assert (defense["before"], defense["after"]) == (7, 0)
    told = _told(record, hero.subject_id)
    assert "rolled 0" not in told, told
    assert "You took 0 damage (rolled 7; Deflect Attacks reduced it by 7 to 0)." in told


def test_a_partial_deflect_tells_what_is_left() -> None:
    hero, wolf = _monk(), _creature()
    table = _Table((f"take:{DA}",), (19,), damage=12, faces={"1d10": 1})
    [record] = _play(hero, [_attack(wolf, hero, redirect=(wolf,))], table, wolf)
    d = json.loads(record.modifiers_json)["hit_defense"]
    assert 0 < d["after"] < d["before"] == 14
    told = _told(record, hero.subject_id)
    assert (
        f"You took {d['after']} damage (rolled 14; Deflect Attacks reduced it by "
        f"{d['reduction']} to {d['after']})." in told
    ), told
    assert f"Your Hit Points: 60 → {60 - d['after']}." in told


def test_uncanny_dodge_tells_the_roll_and_the_halving() -> None:
    hero, wolf = _rogue(), _creature()
    table = _Table((f"take:{UD}",), (19,), damage=5)
    [record] = _play(hero, [_attack(wolf, hero)], table, wolf)
    told = _told(record, hero.subject_id)
    assert "You took 3 damage (rolled 7; Uncanny Dodge reduced it by 4 to 3)." in told


def test_a_decline_is_told_as_before() -> None:
    hero, wolf = _rogue(), _creature()
    table = _Table((hit_defense.DECLINE,), (19,), damage=5)
    [record] = _play(hero, [_attack(wolf, hero)], table, wolf)
    told = _told(record, hero.subject_id)
    assert "You took 7 damage (rolled 7)." in told and "reduced" not in told


def test_a_hidden_deflected_attack_tells_nothing() -> None:
    hero, wolf = _monk(), _creature()
    table = _Table((f"take:{DA}", hit_defense.NO_REDIRECT), (19, 19), damage=5)
    [record] = _play(
        hero, [_attack(wolf, hero, hidden=True, redirect=(wolf,))], table, wolf
    )
    assert _told(record, hero.subject_id) == "The scene continues."


def test_a_companions_deflect_is_not_told_as_yours() -> None:
    hero = _hero("classes.fighter", 3, "classes.fighter.champion")
    monk, wolf = _companion(_monk()), _creature()
    table = _Table((f"take:{DA}",), (19,), damage=5)
    [record] = _play(
        hero, [_attack(wolf, monk)], table, wolf, monk, document=_encounter(hero, wolf)
    )
    assert json.loads(record.modifiers_json)["hit_defense"]["after"] == 0
    told = _told(record, hero.subject_id)
    assert "You took" not in told and "Deflect" not in told, told
