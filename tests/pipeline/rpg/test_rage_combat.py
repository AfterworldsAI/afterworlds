"""CRD Issue 15d (#231): Rage in combat. Rage Damage, Damage Resistance,
the end on falling Unconscious, and the extension by an attack roll against
an enemy.

DIAGNOSTIC ONLY, NOT CREDITED PROOF. C19 (schema 31) is a pending candidate
with no recorded or published package. The C19 runs below use
:func:`c19_variant`: the recorded, selected C18 (``real_index``) with C19's
three Rage benefit facts injected in memory, as C19 proposes them. The Rage
Damage column on the fact is the SRD Barbarian Features table
(``classes.md``:66-232: +2 at levels 1-8, +3 at 9-15, +4 at 16-20). Final
proof waits for the published C19 store. The C18
controls run on the real selected release, with nothing injected.
"""

from __future__ import annotations

import dataclasses
import json
from functools import lru_cache
from typing import Any
from uuid import UUID, uuid4

import pytest

from afterworlds.ingestion.mechanical.models import ComponentHandling
from afterworlds.ingestion.mechanical.representation import (
    ConditionKind,
    DamageType,
    EffectExtensionMeans,
    fact_from_payload,
)
from afterworlds.models.dnd5e_state import (
    ActiveTurn,
    RecordChoice,
    TurnCoordination,
    VocabularyChoice,
)
from afterworlds.models.enums import RollVisibility
from afterworlds.models.rpg import (
    CreatureSaveEffectSelection,
    DiceResult,
    RollProposal,
    SubjectRef,
)
from afterworlds.pipeline.orchestrator.service import _with_fall
from afterworlds.pipeline.rpg import attacks, damage, defense, economy, rage
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.models import AdjudicationPassResult, PlayerInputRequired
from afterworlds.pipeline.rpg.steps import AcceptedDecision, SequenceDice
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import TurnCharacter, with_effects
from afterworlds.services.rules_authority.application import EffectiveFact
from tests.pipeline.rpg.test_creature_attacks import _bite, _ref
from tests.pipeline.rpg.test_creature_effects import _breath
from tests.pipeline.rpg.test_creature_effects import _dice as _creature_dice
from tests.pipeline.rpg.test_falls import _moved
from tests.pipeline.rpg.test_rage import (
    _applied,
    _barbarian,
    _coordination,
    _me,
    _rage,
    _resolve,
    _with_state,
)
from tests.pipeline.rpg.test_weapon_attacks import _creature, _proposal
from tests.rpg_characters import item
from tests.services.dnd5e_state.builders import choice, real_index

RAGE = rage.RAGE


def _rage_damage(level: int) -> int:
    """The SRD Barbarian Features table's Rage Damage column."""
    return 2 if level <= 8 else 3 if level <= 15 else 4


#: C19's proposed payloads for Rage's three benefits (schema 31 as of
#: ``38017ca8``: the column rides on the fact).
_BENEFITS: dict[str, list[dict[str, Any]]] = {
    "rage_damage": [
        {
            "family": "attack_damage_bonus",
            "ability": "strength",
            "made_with": ["weapon", "unarmed_strike"],
            "bonus_by_level": [
                {"level": n, "bonus": _rage_damage(n)} for n in range(1, 21)
            ],
        }
    ],
    "damage_resistance": [
        {
            "family": "damage_response",
            "response": "resistance",
            "scope": "specific",
            "damage_type": kind,
            "except_types": [],
        }
        for kind in ("bludgeoning", "piercing", "slashing")
    ],
    "no_concentration_or_spells": [
        {
            "family": "effect_prohibition",
            "cannot": ["maintain_concentration", "cast_spells"],
        }
    ],
}


def _replaced(record: Any, component: str, facts: list[Any]) -> Any:
    def one(c: Any) -> Any:
        if c.semantic_key != component:
            return c
        return dataclasses.replace(
            c,
            handling=ComponentHandling.MIXED,
            facts=tuple(
                EffectiveFact(fact_key=f"c19-variant:{component}:{i}", fact=f)
                for i, f in enumerate(facts)
            ),
        )

    return dataclasses.replace(
        record, components=tuple(one(c) for c in record.components)
    )


@lru_cache(maxsize=1)
def c19_variant() -> AuthorityIndex:
    """C18 with C19's three Rage benefits typed, in memory."""
    index = real_index()
    records = dict(index.records)
    for component, payloads in _BENEFITS.items():
        records[RAGE] = _replaced(
            records[RAGE], component, [fact_from_payload(p) for p in payloads]
        )
    return dataclasses.replace(index, records=records)


CLUB = dataclasses.replace(item("equipment.weapons.club"), equipped=True)
DAGGER = dataclasses.replace(item("equipment.weapons.dagger"), equipped=True)


STAFF = dataclasses.replace(item("equipment.weapons.quarterstaff"), equipped=True)


def _raging(index: AuthorityIndex | None = None, **kw: Any) -> TurnCharacter:
    """A raging Barbarian 3 (Strength 16) entered in turn 1, holding a Club
    and a Dagger."""
    kw.setdefault("items", (CLUB, DAGGER))
    return _barbarian(raging=True, index=index or c19_variant(), **kw)


def _toppler() -> TurnCharacter:
    """A raging Barbarian 3 holding a Quarterstaff, its Weapon Mastery
    (Topple) chosen."""
    barbarian = _raging(items=(STAFF,))
    mastery = choice(
        real_index(),
        "wm",
        "classes.barbarian.weapon_mastery",
        "weapon_mastery",
        RecordChoice(record_key="equipment.weapons.quarterstaff"),
        RecordChoice(record_key="equipment.weapons.club"),
    )
    state = barbarian.stored.state
    return _with_state(barbarian, choices=(*(state.choices or ()), mastery))


def _turn_of(character: TurnCharacter, instance: int = 2) -> TurnCoordination:
    return TurnCoordination(
        active=ActiveTurn(subject=_me(character), instance=instance),
        next_instance=instance + 1,
    )


class _Dice:
    """Records, in order, each decision asked and each roll requested."""

    def __init__(
        self,
        attack: int,
        damage: tuple[int, ...] = (4,),
        choice: str | None = None,
        saves: tuple[int, ...] = (),
    ) -> None:
        self.d20s = [attack, *saves]
        self.damage, self.choice = damage, choice
        self.events: list[str] = []
        self.requests: list[Any] = []

    def roll_described(self, expression: str, request: Any) -> DiceResult:
        self.events.append(expression)
        self.requests.append(request)
        if "d20" in expression:
            face = self.d20s.pop(0)
            return DiceResult(expression=expression, raw_rolls=(face,), chosen=face)
        count = int(expression.split("d")[0])
        rolls = (self.damage * count)[:count]
        return DiceResult(expression=expression, raw_rolls=rolls, chosen=sum(rolls))

    def roll(self, expression: str) -> DiceResult:  # pragma: no cover - unused
        raise AssertionError("described rolls only")

    def decide(self, request: Any) -> str | None:
        self.events.append(f"decide:{request.options[0].option_id}")
        self.requests.append(request)
        return self.choice


def _attack(
    attacker: TurnCharacter,
    dice: Any,
    coordination: TurnCoordination | None = None,
    weapon: Any = CLUB,
    wolf: Any = None,
    hidden: bool = False,
    **facts: Any,
) -> Any:
    wolf = wolf or _creature(hp=40)
    facts.setdefault("target_is_enemy", True)
    proposal = _proposal(wolf, weapon, **facts)
    if hidden:
        proposal = proposal.model_copy(update={"visibility": RollVisibility.HIDDEN})
    subjects = {attacks.subject_key(wolf): wolf}
    adapter = D20RulesSystemAdapter()
    adapter.require_supported(proposal, attacker, subjects)
    return adapter.resolve_roll(
        proposal,
        attacker,
        None,
        dice,
        gm_cheating=False,
        subjects=subjects,
        coordination=coordination,
    )


def _provenance(record: Any) -> dict[str, Any]:
    found: dict[str, Any] = json.loads(record.modifiers_json)
    return found


def _rage_effects(record: Any) -> list[Any]:
    return [e for e in record.sheet_effects if e.target == "rage"]


# ---------------------------------------------------------------------------
# Controls on the real selected C18 (nothing injected)
# ---------------------------------------------------------------------------


def test_c18_types_no_combat_benefit_so_a_raging_attack_still_refuses() -> None:
    barbarian = _raging(real_index())
    with pytest.raises(AdjudicationRefusal) as caught:
        rage.benefits(real_index())
    assert caught.value.kind is RefusalKind.MISSING_AUTHORITY
    assert rage.executed(barbarian) == frozenset()
    dice = _Dice(15)
    with pytest.raises(AdjudicationRefusal) as caught:
        _attack(barbarian, dice, _turn_of(barbarian))
    assert f"active effect {RAGE}" in caught.value.detail
    assert dice.events == []


def test_c18_refuses_damage_to_a_raging_character_rather_than_take_it_whole() -> None:
    """A fall calls ``take_damage`` with no preflight: on C18 it used to take
    full damage silently while raging; it now refuses on the untyped
    Resistance."""
    barbarian = _raging(real_index())
    with pytest.raises(AdjudicationRefusal) as caught:
        damage.take_damage(barbarian, 8, DamageType.BLUDGEONING, critical=False)
    assert caught.value.kind is RefusalKind.MISSING_AUTHORITY
    with pytest.raises(AdjudicationRefusal):
        damage.preflight(barbarian, DamageType.SLASHING)


# ---------------------------------------------------------------------------
# Rage Damage (C19-shaped variant, diagnostic)
# ---------------------------------------------------------------------------


def test_a_strength_hit_adds_rage_damage_as_a_shown_modifier() -> None:
    barbarian = _raging()
    dice = _Dice(15, (4,), choice="keep_rage")
    record = _attack(barbarian, dice, _turn_of(barbarian))
    p = _provenance(record)
    assert p["hit"] is True
    # 1d4 Club 4 + Strength 3 + Rage Damage 2 (Barbarian 3).
    assert p["damage"]["rolled"] == 9
    damage_request = dice.requests[-1]
    assert ("Rage Damage", 2, f"{RAGE}/rage_damage") in damage_request.modifiers
    shown = sum(m[1] for m in damage_request.modifiers)
    assert 4 + shown == p["damage"]["rolled"]  # dice + shown modifiers = total
    assert p["rage"]["damage_bonus"] == 2
    assert f"feature:{RAGE}" in p["templates"]
    assert "source:classes.barbarian" in p["templates"]


@pytest.mark.parametrize(("level", "bonus"), [(1, 2), (8, 2), (9, 3), (14, 3)])
def test_rage_damage_is_the_column_at_the_barbarian_level(
    level: int, bonus: int
) -> None:
    barbarian = _barbarian(level=level, raging=True, index=c19_variant(), items=(CLUB,))
    wolf = _creature(hp=40)
    prepared = attacks.prepare(
        _proposal(wolf, CLUB, target_is_enemy=True),
        barbarian,
        {attacks.subject_key(wolf): wolf},
    )
    assert prepared.raging is not None
    assert prepared.raging.damage_bonus == bonus


def test_a_critical_hit_doubles_the_dice_not_rage_damage() -> None:
    barbarian = _raging()
    dice = _Dice(20, (4,), choice="keep_rage")
    p = _provenance(_attack(barbarian, dice, _turn_of(barbarian)))
    assert p["critical"] is True
    assert dice.events[-1] == "2d4"
    assert p["damage"]["rolled"] == 4 + 4 + 3 + 2


def test_a_dexterity_finesse_attack_gets_no_rage_damage() -> None:
    barbarian = _raging()
    dice = _Dice(15, (3,), choice="keep_rage")
    p = _provenance(
        _attack(barbarian, dice, _turn_of(barbarian), DAGGER, ability="dexterity")
    )
    assert p["rage"]["damage_bonus"] == 0
    assert all(m[0] != "Rage Damage" for m in dice.requests[-1].modifiers)


def test_a_strength_finesse_attack_gets_rage_damage() -> None:
    barbarian = _raging()
    dice = _Dice(15, (3,), choice="keep_rage")
    p = _provenance(
        _attack(barbarian, dice, _turn_of(barbarian), DAGGER, ability="strength")
    )
    assert p["rage"]["damage_bonus"] == 2


def test_a_rage_that_ended_unrecorded_refuses_the_attack() -> None:
    barbarian = _raging(elapsed=600)
    dice = _Dice(15)
    with pytest.raises(AdjudicationRefusal) as caught:
        _attack(barbarian, dice, _turn_of(barbarian))
    assert caught.value.kind is RefusalKind.MISSING_STATE
    assert dice.events == []


# ---------------------------------------------------------------------------
# Extension by an attack roll against an enemy
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("face", [1, 5, 15, 20], ids=["nat-1", "miss", "hit", "crit"])
def test_the_players_choice_extends_the_rage_hit_or_miss(face: int) -> None:
    barbarian = _raging()
    dice = _Dice(face, choice="extend_rage")
    record = _attack(barbarian, dice, _turn_of(barbarian, 2))
    assert dice.events[0] == "decide:extend_rage"  # asked before any die
    end, renewed = _rage_effects(record)
    assert end.operation == "end_effect" and renewed.operation == "apply_effect"
    after = rage.active(_applied(barbarian, record))
    assert after is not None and after.ends is not None and after.ends.turn
    assert after.ends.turn.created_in_turn == 2
    assert after.instance_id == "rage-1" and after.elapsed_seconds == 0
    assert record.turn_uses == ()  # no Bonus Action
    assert _provenance(record)["rage"]["intent"] == "extend_rage"
    assert _provenance(record)["rage"]["extended"] is True


def test_the_player_may_decline_and_no_decision_source_never_extends() -> None:
    barbarian = _raging()
    declined = _attack(barbarian, _Dice(15, choice="keep_rage"), _turn_of(barbarian))
    assert _rage_effects(declined) == []
    assert _provenance(declined)["rage"]["intent"] == "keep_rage"
    assert _provenance(declined)["rage"]["extended"] is False
    silent = _attack(barbarian, _Dice(15, choice=None), _turn_of(barbarian))
    assert _rage_effects(silent) == []
    assert _provenance(silent)["rage"]["intent"] is None
    assert _provenance(silent)["rage"]["extended"] is False


def _asked(dice: _Dice) -> list[Any]:
    return [r for r in dice.requests if hasattr(r, "options") and hasattr(r, "prompt")]


def test_the_question_does_not_reveal_whether_the_target_is_an_enemy() -> None:
    """The intent is asked the same way for any target in the window; the
    GameMaster's identification is checked privately afterwards. Choosing
    to extend against a non-enemy changes nothing."""
    barbarian = _raging()
    seen = []
    for enemy in (True, False):
        dice = _Dice(15, choice="extend_rage")
        record = _attack(barbarian, dice, _turn_of(barbarian), target_is_enemy=enemy)
        (question,) = _asked(dice)
        seen.append((question.prompt, [o.option_id for o in question.options]))
        assert "enemy" not in question.prompt.lower()
        assert bool(_rage_effects(record)) is enemy
        assert _provenance(record)["rage"]["extended"] is enemy
    assert seen[0] == seen[1]
    assert seen[0][1] == ["extend_rage", "keep_rage"]  # a Club: no Topple option


@pytest.mark.parametrize("coordination", ["entry_turn", "other_subject", "no_turn"])
def test_no_question_or_extension_off_turn_or_on_the_entry_turn(
    coordination: str,
) -> None:
    """A Reaction or another subject's turn never extends (``classes.md``:250
    "on your next turn"); Rage Damage still applies."""
    barbarian = _raging()
    turn = {
        "entry_turn": _turn_of(barbarian, 1),
        "other_subject": TurnCoordination(
            active=ActiveTurn(subject=_me(_barbarian(index=c19_variant())), instance=2),
            next_instance=3,
        ),
        "no_turn": None,
    }[coordination]
    dice = _Dice(15, choice="extend_rage")
    record = _attack(barbarian, dice, turn)
    assert not any(e.startswith("decide") for e in dice.events)
    assert _rage_effects(record) == []
    p = _provenance(record)
    assert p["rage"]["intent"] is None and p["rage"]["extended"] is False
    assert p["rage"]["damage_bonus"] == 2


def test_a_hidden_attack_without_an_election_never_asks_or_extends() -> None:
    barbarian = _raging()
    dice = _Dice(15, choice="extend_rage")
    record = _attack(barbarian, dice, _turn_of(barbarian), hidden=True)
    assert not any(e.startswith("decide") for e in dice.events)
    assert _rage_effects(record) == []


# ---------------------------------------------------------------------------
# The player's standing election, made on entering the Rage
# ---------------------------------------------------------------------------

_ATTACK_ROLL = EffectExtensionMeans.ATTACK_ROLL_AGAINST_ENEMY
_FORCED = EffectExtensionMeans.FORCE_ENEMY_SAVING_THROW


def _elected(barbarian: TurnCharacter, *means: EffectExtensionMeans) -> TurnCharacter:
    """*barbarian* whose standing Rage records the player's election."""
    picks = tuple(
        VocabularyChoice(vocabulary=rage.ELECTION, value=m.value) for m in means
    )
    effects = tuple(
        e.model_copy(update={"selections": picks}) if e.source.record_key == RAGE else e
        for e in barbarian.stored.state.active_effects or ()
    )
    return _with_state(barbarian, active_effects=effects)


@pytest.mark.parametrize(
    ("choice", "means"),
    [
        ("extend_rage", {_ATTACK_ROLL, _FORCED}),
        ("extend_rage_if_save", {_FORCED}),
        ("keep_rage", set()),
        (None, None),
    ],
)
def test_entering_asks_the_standing_election_once(
    choice: str | None, means: set[EffectExtensionMeans] | None
) -> None:
    entering = _barbarian(index=c19_variant())
    dice = _Dice(10, choice=choice)
    record = _resolve(entering, _rage(), _coordination(entering, 1), dice)
    assert [e for e in dice.events if e.startswith("decide")] == ["decide:extend_rage"]
    (question,) = _asked(dice)
    assert "secret" in question.prompt and "enemy" not in question.prompt.lower()
    elected = rage.election(_applied(entering, record))
    assert elected == (None if means is None else frozenset(means))


def test_entering_on_c18_asks_nothing() -> None:
    entering = _barbarian(index=real_index())
    dice = _Dice(10, choice="extend_rage")
    record = _resolve(entering, _rage(), _coordination(entering, 1), dice)
    assert dice.events == []
    assert rage.election(_applied(entering, record)) is None


@pytest.mark.parametrize("hidden", [False, True], ids=["shown", "hidden"])
@pytest.mark.parametrize(
    ("means", "enemy", "extended"),
    [
        ((_ATTACK_ROLL, _FORCED), True, True),
        ((_ATTACK_ROLL, _FORCED), False, False),  # the non-enemy path
        ((), True, False),  # declined at entry
    ],
    ids=["elected", "non-enemy", "declined"],
)
def test_the_election_applies_alike_to_shown_and_hidden_attacks(
    hidden: bool,
    means: tuple[EffectExtensionMeans, ...],
    enemy: bool,
    extended: bool,
) -> None:
    barbarian = _elected(_raging(), *means)
    dice = _Dice(5, choice="keep_rage")  # a miss: the roll alone extends
    record = _attack(
        barbarian, dice, _turn_of(barbarian), hidden=hidden, target_is_enemy=enemy
    )
    assert not any(e.startswith("decide") for e in dice.events)  # never asked
    assert bool(_rage_effects(record)) is extended
    assert _provenance(record)["rage"]["standing_election"] is True


@pytest.mark.parametrize(
    ("face", "extended"), [(15, True), (5, False)], ids=["hit", "missed-topple"]
)
def test_a_hidden_topple_extends_by_its_save_only_when_forced(
    face: int, extended: bool
) -> None:
    barbarian = _elected(_toppler(), _FORCED)
    dice = _Dice(face, (3,), saves=(2,))
    record = _attack(
        barbarian, dice, _turn_of(barbarian), STAFF, hidden=True, mastery=True
    )
    assert not any(e.startswith("decide") for e in dice.events)
    assert _provenance(record)["rage"]["intent"] == "extend_rage_if_save"
    assert bool(_rage_effects(record)) is extended


def test_an_election_carries_over_an_extension() -> None:
    barbarian = _elected(_raging(), _ATTACK_ROLL, _FORCED)
    first = _attack(barbarian, _Dice(15), _turn_of(barbarian), hidden=True)
    assert rage.election(_applied(barbarian, first)) == {_ATTACK_ROLL, _FORCED}


def test_the_enemy_fact_follows_the_election() -> None:
    wolf = _creature(hp=40)
    hidden = _proposal(wolf, CLUB).model_copy(
        update={"visibility": RollVisibility.HIDDEN}
    )
    subjects = {attacks.subject_key(wolf): wolf}
    wants = _elected(_raging(), _ATTACK_ROLL, _FORCED)
    with pytest.raises(AdjudicationRefusal) as caught:
        economy.costs(hidden, wants, subjects, _turn_of(wants, 2))
    assert "target_is_enemy" in caught.value.detail
    declined = _elected(
        _raging(),
    )
    shown = _proposal(wolf, CLUB)
    assert economy.costs(shown, declined, subjects, _turn_of(declined, 2))


def _costs(barbarian: TurnCharacter, turn: TurnCoordination, enemy: bool | None) -> Any:
    wolf = _creature(hp=40)
    return economy.costs(
        _proposal(wolf, CLUB, target_is_enemy=enemy),
        barbarian,
        {attacks.subject_key(wolf): wolf},
        turn,
    )


def test_the_enemy_fact_is_required_in_preflight_only_inside_the_window() -> None:
    barbarian = _raging()
    with pytest.raises(AdjudicationRefusal) as caught:
        _costs(barbarian, _turn_of(barbarian, 2), None)
    assert caught.value.kind is RefusalKind.MISSING_STATE
    assert "target_is_enemy" in caught.value.detail
    assert _costs(barbarian, _turn_of(barbarian, 2), False)
    # The entry turn is not in the window: nothing is asked of the GameMaster.
    assert _costs(barbarian, _turn_of(barbarian, 1), None)
    # A hidden roll never asks the player, so never needs the fact.
    wolf = _creature(hp=40)
    hidden = _proposal(wolf, CLUB).model_copy(
        update={"visibility": RollVisibility.HIDDEN}
    )
    assert economy.costs(
        hidden, barbarian, {attacks.subject_key(wolf): wolf}, _turn_of(barbarian, 2)
    )
    # Not raging, or raging on C18 (refused on the Rage itself later).
    assert _costs(
        _barbarian(index=c19_variant(), items=(CLUB,)), _turn_of(barbarian), None
    )
    assert _costs(_raging(real_index()), _turn_of(barbarian, 2), None)


def test_a_second_attack_in_the_turn_is_not_offered_again() -> None:
    barbarian = _raging()
    first = _attack(barbarian, _Dice(15, choice="extend_rage"), _turn_of(barbarian))
    after = _applied(barbarian, first)
    dice = _Dice(15, choice="extend_rage")
    second = _attack(after, dice, _turn_of(barbarian))
    assert not any(e.startswith("decide") for e in dice.events)
    assert _rage_effects(second) == []


# ---------------------------------------------------------------------------
# Extension by a saving throw the attack forces (Topple)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("face", "save", "extended"),
    [(15, 2, True), (15, 20, True), (5, 2, False)],
    ids=["hit-failed-save", "hit-made-save", "miss-no-save"],
)
def test_a_topple_save_extends_only_when_it_is_actually_forced(
    face: int, save: int, extended: bool
) -> None:
    """The intent "only if it forces a saving throw" extends when Topple's
    save is rolled (on a hit, whatever its result), never on a miss."""
    barbarian = _toppler()
    dice = _Dice(face, (3,), choice="extend_rage_if_save", saves=(save,))
    record = _attack(barbarian, dice, _turn_of(barbarian), STAFF, mastery=True)
    (question,) = _asked(dice)
    assert [o.option_id for o in question.options] == [
        "extend_rage",
        "extend_rage_if_save",
        "keep_rage",
    ]
    assert dice.events[0].startswith("decide")  # before any die
    p = _provenance(record)
    assert ("save" in p["mastery"]) is (face == 15)
    assert p["rage"]["extended"] is extended
    assert bool(_rage_effects(record)) is extended


def test_a_forced_save_on_a_non_enemy_does_not_extend() -> None:
    barbarian = _toppler()
    dice = _Dice(15, (3,), choice="extend_rage_if_save", saves=(2,))
    record = _attack(
        barbarian, dice, _turn_of(barbarian), STAFF, mastery=True, target_is_enemy=False
    )
    assert "save" in _provenance(record)["mastery"]
    assert _rage_effects(record) == []


# ---------------------------------------------------------------------------
# Higher-level Rage features (not executed): refused where they apply
# ---------------------------------------------------------------------------


def test_persistent_rage_refuses_entry_and_a_raging_attack() -> None:
    entering = _barbarian(level=15, index=c19_variant(), items=(CLUB,))
    with pytest.raises(AdjudicationRefusal) as caught:
        _resolve(entering, _rage(), _coordination(entering, 1))
    assert rage.PERSISTENT_RAGE in caught.value.detail
    raging = _raging(level=15)
    dice = _Dice(15, choice="keep_rage")
    with pytest.raises(AdjudicationRefusal) as caught:
        _attack(raging, dice, _turn_of(raging))
    assert rage.PERSISTENT_RAGE in caught.value.detail
    assert dice.events == []


def test_relentless_rage_refuses_a_drop_to_0_before_any_mutation() -> None:
    barbarian = _raging(level=11)
    hp = barbarian.stored.state.hit_points
    assert hp is not None
    with pytest.raises(AdjudicationRefusal) as caught:
        damage.take_damage(barbarian, hp.current + 1, DamageType.FIRE, critical=False)
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert rage.RELENTLESS_RAGE in caught.value.detail
    # Damage that leaves the holder standing is taken as usual.
    kept = damage.take_damage(barbarian, 2, DamageType.SLASHING, critical=False)
    assert kept.taken == 1


# ---------------------------------------------------------------------------
# Damage Resistance and the end on falling Unconscious
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("kind", "taken"),
    [
        (DamageType.BLUDGEONING, 4),
        (DamageType.PIERCING, 4),
        (DamageType.SLASHING, 4),
        (DamageType.FIRE, 9),
    ],
)
def test_physical_damage_is_halved_once(kind: DamageType, taken: int) -> None:
    barbarian = _raging()
    damage.preflight(barbarian, kind)
    result = damage.take_damage(barbarian, 9, kind, critical=False)
    assert result.taken == taken
    assert result.responses == (("resistance",) if taken == 4 else ())


def test_damage_dropping_a_raging_character_to_0_ends_the_rage_with_it() -> None:
    barbarian = _raging()
    hp = barbarian.stored.state.hit_points
    assert hp is not None
    result = damage.take_damage(
        barbarian, hp.current + 1, DamageType.FIRE, critical=False
    )
    assert result.outcome == "unconscious_and_dying"
    ends = [e for e in result.effects if e.target == "rage"]
    assert [e.operation for e in ends] == ["end_effect"]
    assert rage.active(with_effects(barbarian, list(result.effects))) is None


def test_damage_that_leaves_the_character_conscious_keeps_the_rage() -> None:
    barbarian = _raging()
    result = damage.take_damage(barbarian, 2, DamageType.SLASHING, critical=False)
    assert all(e.target != "rage" for e in result.effects)
    assert rage.active(with_effects(barbarian, list(result.effects))) is not None


def test_a_raging_barbarians_armor_class_still_waits_on_unarmored_defense() -> None:
    """Rage no longer blocks the Armor Class reader; Unarmored Defense, a
    separate unexecuted Barbarian feature, does, so creature attacks on any
    Barbarian stay refused."""
    with pytest.raises(AdjudicationRefusal) as caught:
        defense.armor_class(_raging())
    assert "unarmored_defense" in caught.value.detail


def test_concentrating_still_refuses_entry() -> None:
    """No cast path or intentional end of Concentration exists, so the entry
    bar on a character recording its own Concentration stands."""
    from afterworlds.models.dnd5e_state import ActiveEffect, GrantSource

    barbarian = _barbarian(index=c19_variant())
    held = ActiveEffect(
        instance_id=str(uuid4()),
        source=GrantSource(record_key="spells.bless", component_key="effect"),
        concentration=True,
        caster=_me(barbarian),
    )
    state = barbarian.stored.state.model_copy(update={"active_effects": (held,)})
    concentrating = dataclasses.replace(
        barbarian, stored=dataclasses.replace(barbarian.stored, state=state)
    )
    from tests.pipeline.rpg.test_rage import _rage

    with pytest.raises(AdjudicationRefusal) as caught:
        D20RulesSystemAdapter().resolve_roll(
            _rage(),
            concentrating,
            None,
            _Dice(10),
            gm_cheating=False,
            coordination=_turn_of(concentrating),
        )
    assert "Concentration" in caught.value.detail
    assert rage.benefits(c19_variant()).cannot  # read, nothing to bind


# ---------------------------------------------------------------------------
# Real incoming routes: creature attacks, creature save effects, falls
# ---------------------------------------------------------------------------


def test_a_creature_attack_on_a_raging_barbarian_refuses_on_unarmored_defense() -> None:
    barbarian, wolf = _raging(), _creature(hp=40)
    with pytest.raises(AdjudicationRefusal) as caught:
        D20RulesSystemAdapter().resolve_roll(
            _bite(wolf, barbarian),
            barbarian,
            None,
            _Dice(15),
            False,
            {attacks.subject_key(wolf): wolf},
        )
    assert "unarmored_defense" in caught.value.detail
    assert "rage" not in caught.value.detail.replace("unarmored", "")


def test_a_breath_on_a_raging_barbarian_reads_rage_and_takes_acid_whole() -> None:
    """A creature save effect is a real incoming route: Rage resists no acid,
    so the failed save takes the whole roll."""
    from tests.pipeline.rpg.test_creature_effects import _wyrmling

    barbarian, dragon = _raging(level=1), _wyrmling()
    record = D20RulesSystemAdapter().resolve_roll(
        _breath(dragon, barbarian),
        barbarian,
        None,
        _creature_dice([2]),
        False,
        {("creature", str(dragon.subject_id)): dragon},
    )
    [target] = json.loads(record.modifiers_json)["targets"]
    assert target["damage"]["taken"] == 20
    assert rage.active(with_effects(barbarian, list(record.sheet_effects)))


def _trampled(barbarian: TurnCharacter) -> Any:
    """A Centaur's Trampling Charge on *barbarian*, which fails the Strength
    save (both d20s 2): 7 bludgeoning damage and Prone."""
    from afterworlds.models.dnd5e_state import GrantSource, UsageCounter

    centaur_key = "monsters.centaur.centaur_trooper"
    centaur = _creature(centaur_key, hp=45)
    spent = UsageCounter(
        counter_id=f"{centaur_key}/Trampling Charge",
        source=GrantSource(record_key=centaur_key),
        maximum=1,
        expended=1,
    )
    state = centaur.stored.state.model_copy(update={"usage_counters": (spent,)})
    centaur = dataclasses.replace(
        centaur, stored=dataclasses.replace(centaur.stored, state=state)
    )
    proposal = RollProposal(
        check_label="Trampling Charge",
        subsystem_tag="trample",
        visibility=RollVisibility.SHOWN,
        operation="creature_save_effect",
        creature_save_effect=CreatureSaveEffectSelection(
            source=_ref(centaur),
            entry="Trampling Charge",
            targets=(_ref(barbarian),),
            follows_move=True,
        ),
    )
    return D20RulesSystemAdapter().resolve_roll(
        proposal,
        barbarian,
        None,
        _creature_dice([2, 2], d6=3),
        False,
        {("creature", str(centaur.subject_id)): centaur},
    )


def test_a_trample_on_a_raging_barbarian() -> None:
    """A creature save effect dealing bludgeoning damage and Prone."""
    barbarian = _raging(level=1)
    record = _trampled(barbarian)
    [target] = json.loads(record.modifiers_json)["targets"]
    assert target["damage"]["taken"] == 3  # 7 bludgeoning, halved
    after = with_effects(barbarian, list(record.sheet_effects))
    assert rage.active(after) is not None  # Prone does not end it
    assert ConditionKind.PRONE in {
        c.condition for c in after.stored.state.conditions or ()
    }


@pytest.mark.parametrize(
    ("imposes", "kept"),
    [
        ((ConditionKind.PRONE,), True),
        ((ConditionKind.GRAPPLED, ConditionKind.FRIGHTENED), True),
        ((ConditionKind.INCAPACITATED,), False),
        ((ConditionKind.STUNNED,), False),  # brings Incapacitated
        ((ConditionKind.UNCONSCIOUS,), False),
        ((ConditionKind.PRONE, ConditionKind.PARALYZED), False),
    ],
)
def test_a_save_imposing_a_condition_that_ends_the_rage_keeps_it_refused(
    imposes: tuple[ConditionKind, ...], kept: bool
) -> None:
    assert rage.kept_through(_raging(), frozenset(imposes)) is kept


def test_a_raging_fall_is_halved_through_the_turn() -> None:
    barbarian = _raging()
    merged = _with_fall(
        AdjudicationPassResult(proposals=(), writer_views=()),
        _moved(),
        ("character", str(barbarian.sheet_id)),
        barbarian,
        gm_cheating=False,
    )
    assert isinstance(merged, AdjudicationPassResult)
    [record] = merged.proposals
    assert json.loads(record.modifiers_json)["damage"]["taken"] == 2  # 4, halved


def test_a_fall_beside_a_rage_change_in_the_same_turn_is_refused() -> None:
    barbarian = _barbarian(index=c19_variant())
    entered = _resolve(barbarian, _rage(), _coordination(barbarian, 1))
    assert any(e.target == "rage" for e in entered.sheet_effects)
    refused = _with_fall(
        AdjudicationPassResult(proposals=(entered,), writer_views=()),
        _moved(),
        ("character", str(barbarian.sheet_id)),
        barbarian,
        gm_cheating=False,
    )
    assert isinstance(refused, str) and "enter or end the mover's Rage" in refused


def test_a_fall_beside_a_rage_extension_is_ordered_either_way() -> None:
    """An extension (end and re-apply of the same Rage) leaves it standing
    before and after, so the fall is added, its damage halved."""
    barbarian = _raging()
    extended = _attack(barbarian, _Dice(15, choice="extend_rage"), _turn_of(barbarian))
    assert _rage_effects(extended)
    merged = _with_fall(
        AdjudicationPassResult(proposals=(extended,), writer_views=()),
        _moved(),
        ("character", str(barbarian.sheet_id)),
        barbarian,
        gm_cheating=False,
    )
    assert isinstance(merged, AdjudicationPassResult)
    assert json.loads(merged.proposals[-1].modifiers_json)["damage"]["taken"] == 2


# ---------------------------------------------------------------------------
# The real decision source: an action-resolution sequence's dice
# ---------------------------------------------------------------------------


class _Backend:
    """The backend dice: the attack's d20, then each damage die."""

    def __init__(self, attack: int = 15, damage: int = 4) -> None:
        self.attack, self.damage = attack, damage

    def roll(self, expression: str) -> DiceResult:
        face = self.attack if "d20" in expression else self.damage
        return DiceResult(expression=expression, raw_rolls=(face,), chosen=face)


_SEQUENCE = UUID("00000000-0000-0000-0000-00000000a7a9")


def _in_sequence(
    barbarian: TurnCharacter, dice: SequenceDice, enemy: bool | None = True
) -> Any:
    with dice.operation(0, hidden=False):
        return _attack(barbarian, dice, _turn_of(barbarian), target_is_enemy=enemy)


def _sequence_dice(barbarian: TurnCharacter, **kw: Any) -> SequenceDice:
    return SequenceDice(
        backend=_Backend(),
        sequence_id=_SEQUENCE,
        actor=("character", str(barbarian.subject_id)),
        player_rolls=False,
        **kw,
    )


def _paused(barbarian: TurnCharacter, enemy: bool | None = True) -> Any:
    dice = _sequence_dice(barbarian)
    with pytest.raises(PlayerInputRequired) as paused:
        _in_sequence(barbarian, dice, enemy)
    assert paused.value.decision is not None
    assert dice.new_steps == []  # the question comes before any die
    return paused.value.decision


@pytest.mark.parametrize(
    ("option", "extended"), [("extend_rage", True), ("keep_rage", False)]
)
def test_a_sequence_pauses_for_the_question_and_resumes_with_the_answer(
    option: str, extended: bool
) -> None:
    barbarian = _raging()
    snapshot, op, index = _paused(barbarian)
    assert [o.option_id for o in snapshot.options] == ["extend_rage", "keep_rage"]
    accept = AcceptedDecision(snapshot, option, op, index)
    dice = _sequence_dice(barbarian, accept=accept)
    record = _in_sequence(barbarian, dice)
    assert dice.accept is None  # consumed, asked once
    assert bool(_rage_effects(record)) is extended
    # Replayed from the stored decision: the same answer, no new question.
    replay = _sequence_dice(barbarian, decisions={op: [accept]})
    again = _in_sequence(barbarian, replay)
    assert _provenance(again)["rage"] == _provenance(record)["rage"]


def test_the_stored_question_is_the_same_whatever_the_target() -> None:
    barbarian = _raging()
    for_enemy, _, _ = _paused(barbarian, True)
    for_other, _, _ = _paused(barbarian, False)
    assert for_enemy == for_other


def test_a_stale_answer_after_the_window_closed_is_not_reached() -> None:
    """The Rage was extended in the meantime: the question is no longer
    asked, so the pending answer is unreached and the sequence engine
    refuses it ("the submission was not reached")."""
    barbarian = _raging()
    snapshot, op, index = _paused(barbarian)
    first = _attack(barbarian, _Dice(15, choice="extend_rage"), _turn_of(barbarian))
    moved_on = _applied(barbarian, first)
    dice = _sequence_dice(
        moved_on, accept=AcceptedDecision(snapshot, "extend_rage", op, index)
    )
    record = _in_sequence(moved_on, dice)
    assert dice.accept is not None
    assert _rage_effects(record) == []


def test_the_damage_shows_rage_damage_and_the_view_hides_the_enemy_fact() -> None:
    barbarian = _raging()
    snapshot, op, index = _paused(barbarian)
    dice = _sequence_dice(
        barbarian, accept=AcceptedDecision(snapshot, "keep_rage", op, index)
    )
    record = _in_sequence(barbarian, dice)
    rolls = [s.roll for s in dice.new_steps if s.roll is not None]
    damage_roll = rolls[-1]
    shown = {m.label: m.value for m in damage_roll.snapshot.modifier_components}
    assert shown["Rage Damage"] == 2
    assert all(
        m.visibility.value == "player_visible"
        for m in damage_roll.snapshot.modifier_components
    )
    assert damage_roll.result.chosen + sum(shown.values()) == (
        _provenance(record)["damage"]["rolled"]
    )
    view = D20RulesSystemAdapter().to_writer_view(record)
    assert "enemy" not in view.model_dump_json().lower()


def test_relentless_rage_refuses_a_trample_that_drops_the_holder_to_0() -> None:
    """Through the adapter: the guard refuses after the dice, before any
    mutation is returned. (A Dexterity breath on any Barbarian 2+ already
    refuses before any die, on Danger Sense.)"""
    barbarian = _raging(level=11)
    hp = barbarian.stored.state.hit_points
    assert hp is not None
    standing = _trampled(
        _with_state(barbarian, hit_points=hp.model_copy(update={"current": 4}))
    )
    assert json.loads(standing.modifiers_json)["targets"][0]["damage"]["taken"] == 3
    with pytest.raises(AdjudicationRefusal) as caught:
        _trampled(
            _with_state(barbarian, hit_points=hp.model_copy(update={"current": 3}))
        )
    assert rage.RELENTLESS_RAGE in caught.value.detail


def test_subject_ref_shape_unchanged() -> None:
    """The new selection field is optional and defaults to null."""
    wolf = _creature()
    sel = _proposal(wolf, CLUB).weapon_attack
    assert sel is not None and sel.target_is_enemy is None
    assert sel.target == SubjectRef(kind="creature", subject_id=wolf.subject_id)
