"""Prose holds before any die — CRD Issue 15d AC1 (#231 Milestone 1, WS-D).

Each held trait refuses naming itself where its text can apply, and the
route runs where its own text rules it out (counterexamples). Ordinary
delivered Turns witness that a plain attack, turn start and death save
still roll.
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    ConditionKind,
    DamageType,
    DurationKind,
)
from afterworlds.models.dnd5e_state import (
    ChoiceRecord,
    ConditionInstance,
    EffectEnd,
    GrantSource,
    InitiativeEntry,
    RecordChoice,
    SummonOrigin,
    TurnCoordination,
)
from afterworlds.models.enums import DiceHandling, RollVisibility
from afterworlds.models.rpg import DiceResult, RollProposal
from afterworlds.pipeline.rpg import bystanders, damage, lifecycle, prose_holds, saves
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.defense import facts_of
from afterworlds.pipeline.rpg.mastery import reference
from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state.coordination import StoredCoordination
from afterworlds.services.dnd5e_state.turn import TurnCharacter, TurnCreature
from tests.pipeline.rpg.test_ac1_contributor_comparison import (
    _character,
    _creature,
    _damage,
    _dying,
    _edge,
    _key,
)
from tests.pipeline.rpg.test_adjudication_service import (
    _STORY_ID,
    _TURN_ID,
    _FakeProvider,
    _make_assembled,
    _make_session,
)
from tests.pipeline.rpg.test_creature_attacks import _bite, _ref, _resolve
from tests.pipeline.rpg.test_creature_effects import _breath, _wyrmling
from tests.pipeline.rpg.test_creature_effects import _dice as _edge_dice
from tests.pipeline.rpg.test_rage import selected_index
from tests.pipeline.rpg.test_save_contributor_discovery import _turn
from tests.pipeline.rpg.test_turn_sequencing import actor_turn
from tests.pipeline.rpg.test_weapon_attacks import (
    _attacker,
    _dice,
    _proposal,
    _run,
    _shot,
)

_M = "monsters."
#: An end at some turn edge (which one is immaterial here).
_ENDS_AT_ITS_TURN = EffectEnd(kind=DurationKind.SPECIAL)


def _refused(call: Any) -> str:
    with pytest.raises(AdjudicationRefusal) as caught:
        call()
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY, caught.value
    return caught.value.detail


def _set(subject: Any, **update: Any) -> Any:
    state = subject.stored.state.model_copy(update=update)
    return dataclasses.replace(
        subject, stored=dataclasses.replace(subject.stored, state=state)
    )


def _cond(kind: ConditionKind, referent: Any = None) -> ConditionInstance:
    return ConditionInstance(
        instance_id=f"held-{kind.value}",
        condition=kind,
        visibility="visible",  # type: ignore[arg-type]
        referent=referent,
    )


def _dead(creature: TurnCreature) -> TurnCreature:
    death = creature.stored.state.death_state
    assert death is not None
    return _set(creature, death_state=death.model_copy(update={"dead": True}))  # type: ignore[no-any-return]


def _pick(character: TurnCharacter, record: str) -> TurnCharacter:
    recorded = ChoiceRecord(
        choice_id=f"held-{record}",
        source=GrantSource(record_key="classes.warlock"),
        schema_id="held-probe",
        selected=(RecordChoice(record_key=record),),
    )
    state = character.stored.state
    return _set(character, choices=(*(state.choices or ()), recorded))  # type: ignore[no-any-return]


def _mob(template: str, hp: int = 50, **kw: Any) -> TurnCreature:
    return _creature({"creature": template, "hp": hp, **kw})


def _wizard(**kw: Any) -> TurnCharacter:
    return _character({"cls": "classes.wizard", "level": 3, "species": "human", **kw})


# ---------------------------------------------------------------------------
# The tables name reviewed templates
# ---------------------------------------------------------------------------


def test_every_held_template_exists_in_the_bound_index() -> None:
    records = selected_index().records
    keys = (
        prose_holds.MULTIPLE_HEADS.keys()
        | prose_holds.DAMAGE_TRIGGERED.keys()
        | prose_holds.ABSORPTION.keys()
        | prose_holds.CONTACT_DAMAGE.keys()
        | prose_holds.AURA_OF_AUTHORITY.keys()
        | prose_holds.START_TURN_AURAS.keys()
        | prose_holds.START_TURN_SELF.keys()
        | {_M + "rakshasa.rakshasa"}
    )
    assert sorted(k for k in keys if k not in records) == []
    for record in (
        WITCH_SIGHT,
        prose_holds.GIFT_OF_THE_PROTECTORS,
        prose_holds.INVESTMENT,
    ):
        assert record in records, record


# ---------------------------------------------------------------------------
# Weapon attacks: Sneak Attack, Goliath, Witch Sight, Corrosive Form
# ---------------------------------------------------------------------------


def _rogue(*weapons: str) -> TurnCharacter:
    return _character(
        {
            "cls": "classes.rogue",
            "level": 3,
            "species": "human",
            "items": [f"equipment.weapons.{w}" for w in weapons],
        }
    )


def _swing(attacker: TurnCharacter, target: Any, **facts: Any) -> Any:
    weapon = attacker.items[0]
    return _run(
        attacker, target, _proposal(target, weapon, **facts), _dice((19,), (3,))
    )


def test_sneak_attack_holds_a_finesse_weapon_attack() -> None:
    """Linked proof ID kept (#231). Untyped (as before #231 M2), Sneak Attack
    holds a finesse weapon attack by name. The selected release types it: the
    same attack, outside any turn the coordination records, still refuses
    before any die, by name, for its once-per-turn state (its execution is
    test_m2_martial.py's)."""
    from tests.pipeline.rpg import c28_martial

    rogue, wolf = _rogue("dagger"), _mob("animals.wolf")
    untyped = c28_martial.untyped(
        selected_index(), ("classes.rogue.sneak_attack", "sneak_attack")
    )
    held = dataclasses.replace(rogue, index=untyped)
    detail = _refused(lambda: _swing(held, wolf, ability="dexterity"))
    assert "sneak_attack" in detail
    with pytest.raises(AdjudicationRefusal) as caught:
        _swing(rogue, wolf, ability="dexterity")
    assert caught.value.kind is RefusalKind.MISSING_STATE, caught.value
    assert "sneak_attack is once per turn" in caught.value.detail


@pytest.mark.parametrize(
    ("weapon", "facts"),
    [
        ("club", {}),
        (
            "handaxe",  # thrown, but no Ranged weapon (classes.md:6966)
            {
                "range": "within_normal_range",
                "thrown": True,
                "hostiles_within_5_feet": (),
                "target_within_5_feet": False,
            },
        ),
    ],
)
def test_sneak_attack_lets_a_weapon_it_cannot_use_roll(
    weapon: str, facts: dict[str, Any]
) -> None:
    record = _swing(_rogue(weapon), _mob("animals.wolf"), **facts)
    assert record.total is not None


def test_dropping_the_sneak_attack_hold_lets_a_dagger_roll(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Controlled negative: with Sneak Attack off the list, the dagger rolls
    (the omission the hold prevents)."""
    from afterworlds.pipeline.rpg import attacks

    monkeypatch.setattr(
        attacks,
        "ATTACK_CONTRIBUTORS",
        attacks.ATTACK_CONTRIBUTORS - {attacks.SNEAK_ATTACK},
    )
    dagger = _swing(_rogue("dagger"), _mob("animals.wolf"), ability="dexterity")
    assert dagger.total is not None


@pytest.mark.parametrize(
    ("ancestry", "held"),
    [("cloud_giant", False), ("stone_giant", False), ("fire_giant", True)],
)
def test_a_goliaths_attack_is_held_only_for_an_ancestry_that_changes_it(
    ancestry: str, held: bool
) -> None:
    goliath = _character(
        {
            "cls": "classes.fighter",
            "level": 2,  # below the subclass (see _fighter)
            "species": "goliath",
            "choose": ["giant_ancestry", ancestry],
            "items": ["equipment.weapons.club"],
        }
    )
    wolf = _mob("animals.wolf")
    if held:
        # Linked proof ID kept (#231): untyped (as before #231 M2), the
        # benefit that changes the hit holds the attack by name; the selected
        # release types it, so the hit offers it instead
        # (test_m2_giant_ancestry.py executes it).
        from tests.pipeline.rpg.test_m2_giant_ancestry import _c27

        untyped = dataclasses.replace(goliath, index=_c27())
        assert "goliath" in _refused(lambda: _swing(untyped, wolf))
        played = json.loads(_swing(goliath, wolf).modifiers_json)
        assert played["giant_ancestry"]["benefit"] == "fires_burn"
        assert played["giant_ancestry"]["offered"] is True
    else:
        assert _swing(goliath, wolf).total is not None


WITCH_SIGHT = "classes.warlock.eldritch_invocation_options.witch_sight"


def test_witch_sight_needs_no_hold_an_invisible_creatures_attack_refuses() -> None:
    """Linked proof ID kept (#231). Once safe because every attack by or on
    an Invisible creature refused (C28, senses prose); C29 computes that
    sight, so Witch Sight (Level 15+ Warlock, Truesight 30 feet,
    classes.md:9164-9168) is now held by name before any die in both
    directions (test_m2_witch_sight_hold.py covers its siblings)."""
    from tests.pipeline.rpg.test_m2_witch_sight_hold import _warlock

    seer = _warlock()
    wolf = _mob("animals.wolf")
    hidden = _set(wolf, conditions=(_cond(ConditionKind.INVISIBLE),))
    assert WITCH_SIGHT in _refused(lambda: _swing(seer, hidden, distance_ft=5))
    assert WITCH_SIGHT in _refused(
        lambda: _resolve(
            _bite(hidden, seer), seer, {_key(hidden): hidden}, _dice((19,), (3,))
        )
    )
    assert _swing(seer, wolf).total is not None  # visible: nothing to see


def test_corrosive_form_holds_a_touching_hit_and_lets_an_arrow_roll() -> None:
    ooze = _mob(_M + "gray_ooze.gray_ooze", hp=22)
    clubber = _wizard(items=["equipment.weapons.club"])
    assert "Corrosive Form" in _refused(lambda: _swing(clubber, ooze))
    archer, _, shot = _shot("longbow", "arrows")
    assert shot.weapon_attack is not None
    aimed = shot.model_copy(
        update={
            "weapon_attack": shot.weapon_attack.model_copy(
                update={"target": _ref(ooze)}
            )
        }
    )
    assert _run(archer, ooze, aimed, _dice((19,), (3,))).total is not None


# ---------------------------------------------------------------------------
# Damage: Hydra, Absorption, Freeze, Aversion, Death Burst, Gift
# ---------------------------------------------------------------------------


def _hit(target: dict[str, Any], kind: str, most: int | None, amount: int = 4) -> Any:
    return _damage(
        {"subject": target, "damage_type": kind, "most": most, "amount": amount}
    )


HYDRA = {"creature": _M + "hydra.hydra", "hp": 148}


def test_multiple_heads_holds_damage_that_can_reach_25_or_a_hurt_hydra() -> None:
    for most in (None, 25, 40):
        assert "Multiple Heads" in _refused(
            lambda most=most: _hit(HYDRA, "slashing", most)
        )
    hurt = {**HYDRA, "hp": 100, "max_hp": 148}
    assert "Multiple Heads" in _refused(lambda: _hit(hurt, "slashing", 10))
    assert _hit(HYDRA, "slashing", 10)["outcome"] == "damaged"


def test_multiple_heads_backstop_refuses_at_resolution() -> None:
    hydra = _creature(HYDRA)
    damage.preflight(hydra, DamageType.SLASHING, most=10)
    assert "Multiple Heads" in _refused(
        lambda: damage.take_damage(hydra, 30, DamageType.SLASHING, critical=False)
    )


def test_absorption_holds_only_below_the_maximum() -> None:
    golem = {"creature": _M + "iron_golem.iron_golem", "hp": 210}
    assert _hit(golem, "fire", 20)["taken"] == 0  # the typed Immunity
    hurt = {**golem, "hp": 100, "max_hp": 210}
    assert "Fire Absorption" in _refused(lambda: _hit(hurt, "fire", 20))
    assert _hit(hurt, "cold", 20)["outcome"] == "damaged"


@pytest.mark.parametrize(
    ("template", "held", "other"),
    [
        ("water_elemental.water_elemental", "cold", "fire"),
        ("flesh_golem.flesh_golem", "fire", "slashing"),
    ],
)
def test_damage_of_the_trigger_type_is_held(
    template: str, held: str, other: str
) -> None:
    target = {"creature": _M + template, "hp": 90}
    entry = prose_holds.DAMAGE_TRIGGERED[_M + template][0]
    assert entry in _refused(lambda: _hit(target, held, 5))
    assert "outcome" in _hit(target, other, 5)


MAGMIN = {"creature": _M + "magmin.magmin", "hp": 9}


def test_death_burst_holds_damage_that_can_kill_its_holder() -> None:
    assert "Death Burst" in _refused(lambda: _hit(MAGMIN, "cold", 20))
    assert "Death Burst" in _refused(lambda: _hit(MAGMIN, "cold", None))
    assert _hit(MAGMIN, "cold", 4)["outcome"] == "damaged"


def test_death_burst_backstop_refuses_a_kill_and_spares_a_knockout() -> None:
    magmin = _creature(MAGMIN)
    assert "Death Burst" in _refused(
        lambda: damage.take_damage(magmin, 20, DamageType.COLD, critical=False)
    )
    spared = damage.take_damage(
        magmin, 20, DamageType.COLD, critical=False, knock_out=True
    )
    assert spared.outcome == "knocked_out"


def test_dropping_death_burst_lets_the_kill_resolve(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Controlled negative: without the typed trigger read, nothing holds."""
    monkeypatch.setattr(prose_holds, "dies_trigger", lambda _target: None)
    assert _hit(MAGMIN, "cold", 20, amount=20)["outcome"].startswith("died")


def test_gift_of_the_protectors_holds_a_drop_its_holder_can_answer() -> None:
    warded = _pick(_wizard(), prose_holds.GIFT_OF_THE_PROTECTORS)
    hp = warded.stored.state.hit_points
    assert hp is not None
    detail = _refused(
        lambda: damage.preflight(warded, DamageType.COLD, most=hp.current + 5)
    )
    assert prose_holds.GIFT_OF_THE_PROTECTORS in detail
    damage.preflight(warded, DamageType.COLD, most=hp.current - 1)  # survives
    damage.preflight(_wizard(), DamageType.COLD, most=hp.current + 5)  # no pick


# ---------------------------------------------------------------------------
# Saves: Aura of Authority, Greater Magic Resistance, Evasion
# ---------------------------------------------------------------------------

CAPTAIN = _M + "hobgoblins.hobgoblin_captain"


def _breathe(dragon: TurnCreature, *targets: Any, d20s: list[int]) -> Any:
    read = {_key(s): s for s in (dragon, *targets)}
    return D20RulesSystemAdapter().resolve_roll(
        _breath(dragon, *targets), _attacker(), None, _edge_dice(d20s), False, read
    )


def test_aura_of_authority_holds_its_holders_own_save() -> None:
    dragon, captain, wolf = _wyrmling(), _mob(CAPTAIN), _mob("animals.wolf")
    assert "Aura of Authority" in _refused(lambda: _breathe(dragon, captain, d20s=[10]))
    detail = _refused(lambda: _breathe(dragon, wolf, captain, d20s=[10, 10]))
    assert "Aura of Authority" in detail
    # Another saver beside it is the Turn's question (roster tests below).
    read = {_key(s): s for s in (dragon, wolf, captain)}
    D20RulesSystemAdapter().resolve_roll(
        _breath(dragon, wolf), _attacker(), None, _edge_dice([10]), False, read
    )


def test_a_captains_own_save_is_held_on_every_route() -> None:
    detail = _refused(
        lambda: saves.prepare(_mob(CAPTAIN), AbilityScore.DEXTERITY, 15, "held")
    )
    assert "Aura of Authority" in detail
    down = _mob(CAPTAIN, down=True)  # Incapacitated: no aura
    saves.prepare(down, AbilityScore.CONSTITUTION, 15, "held")


def test_greater_magic_resistance_lets_a_nonmagical_save_effect_roll() -> None:
    """A dragon's breath is no spell, magic item or labelled magical
    phenomenon (rules-glossary.md:1062): the Rakshasa saves as anyone does
    (m1-precision; it was held before any die)."""
    dragon, rakshasa = _wyrmling(), _mob(_M + "rakshasa.rakshasa", hp=110)
    record = _breathe(dragon, rakshasa, d20s=[2])  # fails: full damage
    [result] = json.loads(record.modifiers_json)["targets"]
    assert result["save"]["dc"] == 11 and result["damage"]["outcome"] == "damaged"
    assert result["damage"]["taken"] == result["damage"]["rolled"] == 20


def test_greater_magic_resistance_holds_a_magical_save_effect() -> None:
    """The Sphinx of Valor's roar is "a magical roar" (:16154): the
    Rakshasa's automatic success is not executed, so its Third Roar refuses
    by name before any die; the same roar on an Ogre rolls."""
    from afterworlds.models.rpg import CreatureSaveEffectSelection

    sphinx = _mob(_M + "sphinxes.sphinx_of_valor", hp=199)

    def roar(target: TurnCreature, dice: Any) -> Any:
        proposal = _breath(sphinx, target).model_copy(
            update={
                "creature_save_effect": CreatureSaveEffectSelection(
                    source=_ref(sphinx),
                    entry="Third Roar",
                    targets=(_ref(target),),
                    enemies_in_area=(_ref(target),),
                )
            }
        )
        read = {_key(s): s for s in (sphinx, target)}
        return D20RulesSystemAdapter().resolve_roll(
            proposal, _attacker(), None, dice, False, read
        )

    rakshasa = _mob(_M + "rakshasa.rakshasa", hp=110)
    unrolled = _edge_dice([20])
    detail = _refused(lambda: roar(rakshasa, unrolled))
    assert "Greater Magic Resistance" in detail
    unrolled.roll.assert_not_called()
    record = roar(_mob(_M + "ogre.ogre", hp=68), _edge_dice([20]))
    [result] = json.loads(record.modifiers_json)["targets"]
    assert result["save"]["dc"] == 20


def test_every_magical_effect_names_a_bound_creature_entry() -> None:
    index = selected_index()
    for effect in prose_holds.MAGICAL_EFFECTS:
        template, entry = effect.split(":", 1)
        assert template in index.records, effect
        assert any(
            getattr(f, "entry", None) == entry for f in facts_of(index, template)
        )


ASSASSIN = _M + "assassin.assassin"


@pytest.mark.parametrize(("d20", "taken"), [(20, None), (2, 10)])
def test_evasion_replaces_a_half_damage_saves_results(
    d20: int, taken: int | None
) -> None:
    """Success: no damage; failure: half (the breath rolls 20)."""
    dragon, assassin = _wyrmling(), _mob(ASSASSIN, hp=97)
    record = _breathe(dragon, assassin, d20s=[d20])
    [result] = json.loads(record.modifiers_json)["targets"]
    assert result["evasion"] == ASSASSIN + "/Evasion"
    got = result.get("damage", {}).get("taken")
    assert got == taken


def test_an_incapacitated_assassin_has_no_evasion() -> None:
    dragon = _wyrmling()
    assassin = _set(_mob(ASSASSIN, hp=97), conditions=(_cond(ConditionKind.STUNNED),))
    record = _breathe(dragon, assassin, d20s=[20])
    [result] = json.loads(record.modifiers_json)["targets"]
    assert "evasion" not in result


def test_dropping_evasion_is_visible(monkeypatch: pytest.MonkeyPatch) -> None:
    """Controlled negative: without the override read, a success takes half."""
    from afterworlds.pipeline.rpg import creature_effects

    monkeypatch.setattr(creature_effects, "_evasion", lambda *_: None)
    record = _breathe(_wyrmling(), _mob(ASSASSIN, hp=97), d20s=[20])
    [result] = json.loads(record.modifiers_json)["targets"]
    assert "evasion" not in result and result["damage"]["taken"] == 10


def test_a_chain_familiars_effect_is_held_for_an_unread_or_invested_summoner() -> None:
    warlock = _wizard()
    familiar = _set(
        _mob("animals.cat", hp=1),
        summon=SummonOrigin(
            source=GrantSource(record_key="spells.find_familiar"),
            summoner_subject=warlock.subject_id,
        ),
    )
    invested = _pick(warlock, prose_holds.INVESTMENT)
    unread: dict[tuple[str, str], Any] = {}
    for read in (unread, {_key(invested): invested}):
        detail = _refused(
            lambda read=read: prose_holds.refuse_familiar_effect(familiar, read)
        )
        assert prose_holds.INVESTMENT in detail
    prose_holds.refuse_familiar_effect(familiar, {_key(warlock): warlock})
    prose_holds.refuse_familiar_effect(_mob("animals.cat", hp=1), {})


# ---------------------------------------------------------------------------
# Turn starts: Berserk, Barbed Hide, auras
# ---------------------------------------------------------------------------


def _begin(subject: Any, *others: Any) -> Any:
    actor = subject if isinstance(subject, TurnCharacter) else _attacker()
    read = {_key(s): s for s in (subject, *others)}
    return D20RulesSystemAdapter().resolve_roll(
        _edge(subject), actor, None, _edge_dice([10, 10], 6), False, read
    )


def test_berserk_holds_a_bloodied_golems_turn_start() -> None:
    golem = _M + "clay_golem.clay_golem"
    bloodied = _creature({"creature": golem, "hp": 40, "max_hp": 123})
    assert "Berserk" in _refused(lambda: _begin(bloodied))
    _begin(_creature({"creature": golem, "hp": 123}))


def test_barbed_hide_holds_a_turn_start_in_a_grapple() -> None:
    devil = _mob(_M + "barbed_devil.barbed_devil", hp=110)
    wolf = _mob("animals.wolf")
    held = _set(wolf, conditions=(_cond(ConditionKind.GRAPPLED, reference(devil)),))
    assert "Barbed Hide" in _refused(lambda: _begin(devil, held))
    gripped = _set(devil, conditions=(_cond(ConditionKind.GRAPPLED, reference(wolf)),))
    assert "Barbed Hide" in _refused(lambda: _begin(gripped))
    _begin(devil, wolf)


# ---------------------------------------------------------------------------
# Inactive auras and features while Incapacitated
# ---------------------------------------------------------------------------


def _paladin(*conditions: ConditionKind) -> TurnCharacter:
    paladin = _character({"cls": "classes.paladin", "level": 6, "species": "human"})
    return _set(paladin, conditions=tuple(_cond(c) for c in conditions))  # type: ignore[no-any-return]


def test_an_incapacitated_paladins_aura_asks_no_bystander_question() -> None:
    elsewhere = [("character", "someone")]
    bystanders.check_auras([_paladin(ConditionKind.INCAPACITATED)], elsewhere, None)
    with pytest.raises(AdjudicationRefusal):
        bystanders.check_auras([_paladin()], elsewhere, None)


def test_an_unstated_range_asks_about_what_the_aura_changes() -> None:
    """m1-playtest-combat: an immunity aura over a no-save condition asks for
    auras_in_range about the condition, not "the savers"."""
    with pytest.raises(AdjudicationRefusal) as caught:
        bystanders.check_auras(
            [_paladin()], [("character", "x")], None, what="this condition"
        )
    assert caught.value.kind is RefusalKind.MISSING_STATE
    assert "cover this condition, in auras_in_range" in caught.value.detail


def test_a_holder_changing_this_turn_keeps_its_aura_question() -> None:
    paladin = _paladin(ConditionKind.INCAPACITATED)
    unsettled = frozenset({str(paladin.subject_id)})
    with pytest.raises(AdjudicationRefusal):
        bystanders.check_auras(
            [paladin], [("character", "x")], None, unsettled=unsettled
        )


def test_boon_of_fate_is_not_switched_off_by_incapacitation() -> None:
    assert not {k for k in bystanders.OFF_WHILE_INCAPACITATED if "fate" in k}


def test_a_dying_paladins_own_death_save_rolls() -> None:
    """Its own aura is inactive while it is Incapacitated: the death save
    rolls, with none of its bonus. Awake, its saves take the aura (recorded
    C25 executes it), or refuse naming it where the aura is not executable
    (an override leaves it uncertified; superseded C24 left it untyped)."""
    from afterworlds.pipeline.rpg import auras
    from tests.pipeline.rpg.test_award_aura_certification import _feature_overridden

    prepared = lifecycle.prepare(_dying(_paladin()))
    assert prepared.expression and prepared.aura is None
    awake = saves.prepare(_paladin(), AbilityScore.WISDOM, 15, "held")
    assert "aura_of_protection" in awake.breakdown
    uncertified = dataclasses.replace(
        _paladin(), index=_feature_overridden(auras.PROTECTION)
    )
    detail = _refused(
        lambda: saves.prepare(uncertified, AbilityScore.WISDOM, 15, "held")
    )
    assert "aura_of_protection" in detail


def test_an_incapacitated_monks_evasion_is_off() -> None:
    monk = _character({"cls": "classes.monk", "level": 7, "species": "human"})
    assert "evasion" in _refused(
        lambda: saves.prepare(monk, AbilityScore.DEXTERITY, 15, "held")
    )
    stunned = _set(monk, conditions=(_cond(ConditionKind.STUNNED),))
    assert saves.prepare(stunned, AbilityScore.DEXTERITY, 15, "held").automatic_failure


# ---------------------------------------------------------------------------
# Ordinary delivered Turns still roll
# ---------------------------------------------------------------------------


def test_a_delivered_turn_rolls_a_rogues_club_attack() -> None:
    rogue, wolf = _rogue("club"), _mob("animals.wolf")
    proposal = _proposal(wolf, rogue.items[0])
    result, dice = _turn(rogue, proposal, [], subjects=(rogue, wolf))
    assert dice.roll.called and result is not None


def _wielding_wizard() -> TurnCharacter:
    from tests.pipeline.rpg.test_weapon_attacks import CLUB

    return _attacker(CLUB)


def _effects_on(result: Any, subject: Any) -> dict[str, Any]:
    [record] = result.proposals
    return {
        e.target: json.loads(e.value_json)
        for e in record.sheet_effects
        if e.subject_id == subject.subject_id
    }


def test_a_delivered_turn_drops_a_character_treated_death_burst_holder() -> None:
    """m1-precision: under character treatment a Dust Mephit falls
    Unconscious at 0 and does not die, so its Death Burst cannot fire and the
    Club rolls (dice: 12; 11 damage, 9 past 0, under its maximum 17). The
    same Club on a monster-treated one refuses before any die."""
    wizard = _wielding_wizard()
    spec = {"creature": _M + "mephits.dust_mephit", "hp": 2, "max_hp": 17}
    held = _creature({**spec, "treatment": "character"})
    result, dice = _turn(
        wizard, _proposal(held, wizard.items[0]), [], subjects=(wizard, held)
    )
    assert dice.roll.called
    effects = _effects_on(result, held)
    assert effects["current_hp"] == 0 and "unconscious" in effects
    assert effects["death_state"]["dead"] is False
    monster = _creature(spec)
    with pytest.raises(AdjudicationRefusal) as caught:
        _turn(
            wizard, _proposal(monster, wizard.items[0]), [], subjects=(wizard, monster)
        )
    assert "Death Burst" in caught.value.detail


def test_a_delivered_turn_lets_a_rakshasa_save_against_a_breath() -> None:
    """m1-precision: a dragon's breath is not magical, so the Rakshasa's
    Dexterity save rolls in the ordinary Turn (12 + 3 against DC 11: half)."""
    wizard, dragon = _wielding_wizard(), _wyrmling()
    rakshasa = _mob(_M + "rakshasa.rakshasa", hp=110)
    result, dice = _turn(
        wizard, _breath(dragon, rakshasa), [], subjects=(dragon, wizard, rakshasa)
    )
    assert dice.roll.called
    [record] = result.proposals
    [target] = json.loads(record.modifiers_json)["targets"]
    assert target["save"]["dc"] == 11
    assert _effects_on(result, rakshasa)["current_hp"] == 110 - 6


def test_a_delivered_turn_lets_a_character_strike_an_orc_it_cannot_drop() -> None:
    """m1-precision: another character's Club now hands its bound (8) to the
    Orc's Relentless Endurance check, so an Orc at 20 Hit Points is struck
    in the ordinary Turn; at 3 it still refuses before any die (this route
    cannot ask the Orc's player)."""
    wizard = _wielding_wizard()
    orc = _character({"cls": "classes.wizard", "level": 3, "species": "orc", "hp": 20})
    result, dice = _turn(
        wizard, _proposal(orc, wizard.items[0]), [], subjects=(wizard, orc)
    )
    assert dice.roll.called and result is not None
    low = _character({"cls": "classes.wizard", "level": 3, "species": "orc", "hp": 3})
    with pytest.raises(AdjudicationRefusal) as caught:
        _turn(wizard, _proposal(low, wizard.items[0]), [], subjects=(wizard, low))
    assert "relentless_endurance" in caught.value.detail


@pytest.mark.parametrize(
    ("hp", "vulnerable", "rolls"),
    [(8, False, False), (9, False, True), (16, True, False), (17, True, True)],
)
def test_the_orc_bound_is_exact_and_doubles_for_vulnerability(
    monkeypatch: pytest.MonkeyPatch, hp: int, vulnerable: bool, rolls: bool
) -> None:
    """m1-precision: the Club's bound is 8, so an Orc at 8 Hit Points refuses
    and one at 9 is struck. A Vulnerable Orc's bound doubles to 16 before any
    die. No typed character grant gives Vulnerability today, so it is
    simulated here."""
    from afterworlds.ingestion.mechanical.representation import DamageResponseKind
    from afterworlds.pipeline.rpg import damage
    from afterworlds.pipeline.rpg.dice import parse_expression
    from tests.pipeline.rpg import test_save_contributor_discovery as discovery

    def honest() -> MagicMock:  # the shared 12 on every die overruns a d4
        dice = MagicMock()

        def roll(e: str) -> DiceResult:
            count, sides, _, _ = parse_expression(e)
            raw = (min(12, sides),) * count
            return DiceResult(expression=e, raw_rolls=raw, chosen=sum(raw))

        dice.roll.side_effect = roll
        return dice

    monkeypatch.setattr(discovery, "_death_dice", honest)
    if vulnerable:
        monkeypatch.setattr(
            damage,
            "damage_responses",
            lambda *_a, **_k: (DamageResponseKind.VULNERABILITY,),
        )
    wizard = _wielding_wizard()
    orc = _character({"cls": "classes.wizard", "level": 3, "species": "orc", "hp": hp})
    proposal = _proposal(orc, wizard.items[0])
    if rolls:
        _, dice = _turn(wizard, proposal, [], subjects=(wizard, orc))
        assert dice.roll.called
        return
    with pytest.raises(AdjudicationRefusal) as caught:
        _turn(wizard, proposal, [], subjects=(wizard, orc))
    assert "relentless_endurance" in caught.value.detail


def test_a_delivered_turn_rolls_a_death_save_beside_an_incapacitated_paladin() -> None:
    down = _dying(_wizard())
    paladin = _paladin(ConditionKind.INCAPACITATED)
    _, dice = _turn(
        down,
        _edge(down),  # whose auras reach it is not stated
        [paladin],
        document=TurnCoordination(),
        subjects=(down,),
    )
    assert dice.roll.called


def test_a_delivered_turn_refuses_a_death_save_beside_an_active_paladin() -> None:
    """Counterexample: the active aura's unstated reach still refuses."""
    down, paladin = _dying(_wizard()), _paladin()
    with pytest.raises(AdjudicationRefusal) as caught:
        _turn(
            down, _edge(down), [paladin], document=TurnCoordination(), subjects=(down,)
        )
    assert caught.value.kind is RefusalKind.MISSING_STATE


def test_a_timed_incapacitation_keeps_the_aura_question() -> None:
    """A Stun that ends at an edge may lapse earlier in the same Turn, so
    the holder is not switched off (fail closed)."""
    timed = _cond(ConditionKind.STUNNED).model_copy(update={"ends": _ENDS_AT_ITS_TURN})
    paladin = _set(_paladin(), conditions=(timed,))
    assert not bystanders.settled_incapacitated(paladin)
    with pytest.raises(AdjudicationRefusal):
        bystanders.check_auras([paladin], [("character", "x")], None)
    assert bystanders.settled_incapacitated(_paladin(ConditionKind.STUNNED))


# ---------------------------------------------------------------------------
# Delivered multi-operation Turns: a hold judged on the Turn's state
# ---------------------------------------------------------------------------


def _low_dice() -> Any:
    dice = MagicMock()

    def roll(expression: str) -> DiceResult:
        face = 15 if "d20" in expression else 1
        return DiceResult(expression=expression, raw_rolls=(face,), chosen=face)

    dice.roll.side_effect = roll
    return dice


def _many(
    sheet: TurnCharacter,
    proposals: list[RollProposal],
    *subjects: Any,
    document: TurnCoordination | None = None,
) -> Any:
    by_id = {str(s.subject_id): s for s in (sheet, *subjects)}
    dice = _low_dice()
    loader = (
        actor_turn(sheet)
        if document is None
        else lambda _story: StoredCoordination(_STORY_ID, 1, document)
    )
    RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        subject_loader=lambda _story, ref: by_id[str(ref.subject_id)],
        coordination_loader=loader,
        bounded_loader=lambda _story, _ref: [],
        aura_loader=lambda _story: [],
    ).adjudicate(
        _make_assembled(),
        _make_session(DiceHandling.AI_ROLLS),
        sheet,
        dice,
        provider=_FakeProvider(
            [p.model_dump(mode="json", exclude_none=True) for p in proposals]
        ),
        story_id=_STORY_ID,
        originating_turn_id=_TURN_ID,
    )
    return dice


def _fighter() -> TurnCharacter:
    # Fighter 2: below the subclass, whose Improved Critical holds every
    # Champion 3+ attack (an unchosen one refuses, #231 AC2).
    return _character(
        {
            "cls": "classes.fighter",
            "level": 2,
            "species": "human",
            "items": ["equipment.weapons.club"],
        }
    )


@pytest.mark.parametrize(
    "target",
    [
        {"creature": _M + "magmin.magmin", "hp": 15},  # each hit's most is 11
        HYDRA,  # each under 25
        # Historical: the Troll (Loathsome Limbs) was held here on C25
        # (m1-playtest-combat, the recorded over-hold); C26 tallies each hit's
        # Slashing, see test_two_hits_on_a_typed_troll_roll below.
    ],
)
def test_a_second_hit_on_a_held_target_needs_a_later_turn(
    target: dict[str, Any],
) -> None:
    """Each hit alone cannot reach the threshold (club most 11, bite most
    14); together they can, which the preflight's Turn state cannot see."""
    held = _creature(target)
    with pytest.raises(AdjudicationRefusal) as caught:
        _club_then_bite(held)
    assert caught.value.kind is RefusalKind.INVALID_SELECTION, caught.value
    assert "needs a later turn" in caught.value.detail


def _turn_edge(operation: str, subject: Any) -> RollProposal:
    return RollProposal(
        check_label=operation,
        subsystem_tag="turn",
        visibility=RollVisibility.SHOWN,
        operation=operation,
        subject=_ref(subject),
    )


def _club_then_bite(target: Any) -> Any:
    fighter, wolf = _fighter(), _mob("animals.wolf", hp=11)
    proposals = [
        _proposal(target, fighter.items[0]),
        _turn_edge("end_turn", fighter),
        _turn_edge("begin_turn", wolf),
        _bite(wolf, target),
    ]
    return _many(fighter, proposals, target, wolf)


def test_two_hits_on_an_ordinary_target_roll() -> None:
    assert _club_then_bite(_mob("animals.wolf", hp=40)).roll.called


_TROLL = {"creature": _M + "troll.troll", "hp": 84}


def test_two_hits_on_a_typed_troll_roll() -> None:
    """C26 types Loathsome Limbs: each hit's Slashing is tallied on the state
    the Turn advanced, so a second hit in one Turn is no longer held (the C25
    over-hold, m1-playtest-combat, lifted)."""
    assert _club_then_bite(_creature(_TROLL)).roll.called


def test_an_untyped_troll_still_needs_a_later_turn(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Controlled negative: with the typed trait unread (a binding that does
    not type it, as C25), the second hit is held again before any die."""
    from afterworlds.pipeline.rpg import troll_limbs

    monkeypatch.setattr(troll_limbs, "severance", lambda _s: None)
    with pytest.raises(AdjudicationRefusal) as caught:
        _club_then_bite(_creature(_TROLL))
    assert caught.value.kind is RefusalKind.INVALID_SELECTION, caught.value
    assert "needs a later turn" in caught.value.detail


def test_without_the_turn_check_the_second_hit_rolls(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Controlled negative: the service check is what refuses."""
    monkeypatch.setattr(D20RulesSystemAdapter, "prose_held_targets", lambda *_: set())
    magmin = _creature({"creature": _M + "magmin.magmin", "hp": 15})
    assert _club_then_bite(magmin).roll.called


def test_a_golems_turn_after_a_hit_this_turn_needs_a_later_turn() -> None:
    fighter = _fighter()
    golem = _creature(
        {"creature": _M + "clay_golem.clay_golem", "hp": 65, "max_hp": 123}
    )
    proposals = [
        _proposal(golem, fighter.items[0]),
        _turn_edge("end_turn", fighter),
        _turn_edge("begin_turn", golem),
    ]
    with pytest.raises(AdjudicationRefusal) as caught:
        _many(fighter, proposals, golem)
    assert "needs a later turn" in caught.value.detail


def test_one_hit_on_a_held_target_rolls() -> None:
    fighter = _fighter()
    magmin = _creature({"creature": _M + "magmin.magmin", "hp": 15})
    assert _many(fighter, [_proposal(magmin, fighter.items[0])], magmin).roll.called


# ---------------------------------------------------------------------------
# Delivered Turns beside the encounter's roster: start-of-turn auras and
# Aura of Authority, with the GameMaster's range and ally evidence
# ---------------------------------------------------------------------------

GHAST = _M + "ghast.ghast"


def _roster(*combatants: Any, begun: Any = None) -> TurnCoordination:
    """Combat in *combatants*' order; *begun*'s turn under way, if given."""
    order = tuple(
        InitiativeEntry(subject=reference(c), total=20 - n)
        for n, c in enumerate(combatants)
    )
    doc, _ = coordination.start_encounter(
        TurnCoordination(), order, encounter_id=uuid4()
    )
    if begun is not None:
        doc, _ = coordination.apply_edge(
            doc, "begin", reference(begun), begun_this_turn=False
        )
    return doc


def _stating(proposal: RollProposal, *named: Any) -> RollProposal:
    """*proposal* with the GameMaster's auras_in_range: *named* covers it."""
    stated = tuple(_ref(n) for n in named)
    for field in ("weapon_attack", "creature_attack", "creature_save_effect"):
        selection = getattr(proposal, field)
        if selection is not None:
            return proposal.model_copy(
                update={field: selection.model_copy(update={"auras_in_range": stated})}
            )
    return proposal.model_copy(update={"auras_in_range": stated})


def _caught(call: Any) -> AdjudicationRefusal:
    with pytest.raises(AdjudicationRefusal) as caught:
        call()
    return caught.value


def _undisclosed(refusal: AdjudicationRefusal, *holders: Any) -> None:
    """The detail names no combatant: the roster may hold ones the player
    has not met."""
    for holder in holders:
        assert str(holder.subject_id) not in refusal.detail
    lowered = refusal.detail.lower()
    for word in ("ghast", "stench", "hobgoblin", "authority", "mouther"):
        assert word not in lowered, refusal.detail


def _lone_start(ghast: Any, *named: Any) -> Any:
    fighter = _fighter()
    edge = _stating(_edge(fighter), *named) if named else _edge(fighter)
    return _many(fighter, [edge], ghast, document=_roster(fighter, ghast))


def test_a_lone_turn_start_beside_an_unnamed_roster_ghast_asks_the_gamemaster() -> None:
    """The gap: the Turn names only the fighter, yet the roster's Ghast is
    found and its unstated range asked about before any die."""
    ghast = _mob(GHAST, hp=36)
    refusal = _caught(lambda: _lone_start(ghast))
    assert refusal.kind is RefusalKind.MISSING_STATE, refusal
    assert "auras_in_range" in refusal.detail
    _undisclosed(refusal, ghast)


def test_a_ghast_stated_out_of_range_lets_the_turn_start() -> None:
    fighter, ghast = _fighter(), _mob(GHAST, hp=36)
    edge = _stating(_edge(fighter))  # an empty list: none reaches it
    _many(fighter, [edge], ghast, document=_roster(fighter, ghast))


def test_a_ghast_stated_in_range_refuses_the_turn_start() -> None:
    ghast = _mob(GHAST, hp=36)
    refusal = _caught(lambda: _lone_start(ghast, ghast))
    assert refusal.kind is RefusalKind.UNSUPPORTED_CAPABILITY, refusal
    _undisclosed(refusal, ghast)


@pytest.mark.parametrize(
    "template",
    [
        "gibbering_mouther.gibbering_mouther",
        "hezrou.hezrou",
        "pit_fiend.pit_fiend",
        "sea_hag.sea_hag",
    ],
)
def test_every_start_turn_aura_holder_on_the_roster_asks(template: str) -> None:
    refusal = _caught(lambda: _lone_start(_mob(_M + template)))
    assert refusal.kind is RefusalKind.MISSING_STATE, refusal


@pytest.mark.parametrize(
    "holder",
    [
        _dead(_mob(GHAST, hp=36)),
        # "doesn't have the Incapacitated condition" (:6991): off while down.
        _mob(_M + "gibbering_mouther.gibbering_mouther", down=True),
    ],
)
def test_an_inactive_roster_holder_asks_nothing(holder: Any) -> None:
    _lone_start(holder)


def test_a_stunned_ghast_still_asks_its_stench_has_no_such_clause() -> None:
    stunned = _set(_mob(GHAST, hp=36), conditions=(_cond(ConditionKind.STUNNED),))
    assert _caught(lambda: _lone_start(stunned)).kind is RefusalKind.MISSING_STATE


def test_a_ghasts_own_turn_start_asks_nothing() -> None:
    fighter, ghast = _fighter(), _mob(GHAST, hp=36)
    _many(
        fighter,
        [_edge(ghast)],
        ghast,
        document=_roster(ghast, fighter),
    )


def test_a_hidden_turns_aura_question_is_withheld() -> None:
    fighter, ghast = _fighter(), _mob(GHAST, hp=36)
    edge = _edge(fighter).model_copy(update={"visibility": RollVisibility.HIDDEN})
    refusal = _caught(
        lambda: _many(fighter, [edge], ghast, document=_roster(fighter, ghast))
    )
    assert refusal.kind is RefusalKind.MISSING_STATE
    assert "auras_in_range" not in refusal.detail
    _undisclosed(refusal, ghast)


def test_an_unreadable_roster_combatant_fails_closed_unnamed() -> None:
    fighter, ghost = _fighter(), _mob(GHAST, hp=36)
    # The roster names it; the reader cannot read it (not passed to _many).
    refusal = _caught(
        lambda: _many(fighter, [_edge(fighter)], document=_roster(fighter, ghost))
    )
    assert refusal.kind is RefusalKind.MISSING_STATE, refusal
    _undisclosed(refusal, ghost)


def test_an_ordinary_roster_lets_the_turn_start() -> None:
    fighter, wolf = _fighter(), _mob("animals.wolf")
    _many(fighter, [_edge(fighter)], wolf, document=_roster(fighter, wolf))


def test_without_the_roster_check_the_lone_turn_start_runs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Controlled negative: the service's roster check is what asks."""
    monkeypatch.setattr(prose_holds, "check_covering", lambda *_a: set())
    _lone_start(_mob(GHAST, hp=36))


BARBED = _M + "barbed_devil.barbed_devil"


@pytest.mark.parametrize("gripped", ["roster_wolf", "sheet", None])
def test_a_barbed_devils_turn_start_finds_its_unnamed_grapple(
    gripped: str | None,
) -> None:
    """Gap 1's Barbed Hide victims: the Turn names only the devil's edge; a
    roster wolf, or the acting character, it grapples is found and refuses
    before any die (the devil is the Turn's own subject, so it is named).
    Counterexample: nobody in its grapple, the turn starts."""
    devil, fighter = _mob(BARBED, hp=110), _fighter()
    wolf = _mob("animals.wolf")
    grip = (_cond(ConditionKind.GRAPPLED, reference(devil)),)
    if gripped == "roster_wolf":
        wolf = _set(wolf, conditions=grip)
    if gripped == "sheet":
        fighter = _set(fighter, conditions=grip)
    document = _roster(devil, fighter, wolf)

    def run() -> Any:
        return _many(fighter, [_edge(devil)], devil, wolf, document=document)

    if gripped is None:
        run()
        return
    assert "Barbed Hide" in _refused(run)


def _club(fighter: TurnCharacter, target: Any, *named: Any, stated: bool) -> Any:
    swing = _proposal(target, fighter.items[0])
    return _stating(swing, *named) if stated else swing


@pytest.mark.parametrize(
    ("stated", "named", "outcome"),
    [
        (False, False, RefusalKind.MISSING_STATE),
        (True, True, RefusalKind.UNSUPPORTED_CAPABILITY),
        (True, False, None),
    ],
)
def test_a_characters_attack_roll_beside_a_roster_captain(
    stated: bool, named: bool, outcome: RefusalKind | None
) -> None:
    """Gap 2: the character's own roll. Named: the GameMaster counts it the
    captain's ally within 10 feet; an empty list: not."""
    fighter, wolf, captain = _fighter(), _mob("animals.wolf"), _mob(CAPTAIN)
    swing = _club(fighter, wolf, *((captain,) if named else ()), stated=stated)
    document = _roster(fighter, wolf, captain, begun=fighter)

    def run() -> Any:
        return _many(fighter, [swing], wolf, captain, document=document)

    if outcome is None:
        assert run().roll.called
        return
    refusal = _caught(run)
    assert refusal.kind is outcome, refusal
    _undisclosed(refusal, captain)


@pytest.mark.parametrize(
    ("stated", "named", "outcome"),
    [
        (False, False, RefusalKind.MISSING_STATE),
        (True, True, RefusalKind.UNSUPPORTED_CAPABILITY),
        (True, False, None),
    ],
)
def test_a_creatures_attack_roll_beside_a_roster_captain(
    stated: bool, named: bool, outcome: RefusalKind | None
) -> None:
    """Gap 1: the ally the Turn never names the captain beside."""
    fighter, wolf, captain = _fighter(), _mob("animals.wolf"), _mob(CAPTAIN)
    bite = _bite(wolf, fighter)
    if stated:
        bite = _stating(bite, *((captain,) if named else ()))
    document = _roster(wolf, fighter, captain, begun=wolf)

    def run() -> Any:
        return _many(fighter, [bite], wolf, captain, document=document)

    if outcome is None:
        assert run().roll.called
        return
    refusal = _caught(run)
    assert refusal.kind is outcome, refusal
    _undisclosed(refusal, captain)


@pytest.mark.parametrize("captain", [_dead(_mob(CAPTAIN)), _mob(CAPTAIN, down=True)])
def test_an_inactive_roster_captain_asks_nothing(captain: Any) -> None:
    fighter, wolf = _fighter(), _mob("animals.wolf")
    bite = _bite(wolf, fighter)
    document = _roster(wolf, fighter, captain, begun=wolf)
    assert _many(fighter, [bite], wolf, captain, document=document).roll.called
