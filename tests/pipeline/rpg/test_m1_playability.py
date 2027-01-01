"""CRD Issue 15d (#231 M1): playability over-refusals and wrong answers on
delivered routes, each with its applicable and inapplicable case.

* An unmade Weapon Mastery choice (``classes.md``:4727 Fighter, :262
  Barbarian) refuses, before any die, only an attack whose weapon the
  missing pick could cover; the sheet's repair then plays it with its
  mastery.
* A creature's conditional *condition* Immunity (Archmage: Charmed with
  Mind Blank; Vampire Familiar) changes no damage; a selected resistance
  (Half-Dragon) only the types it may select. The condition side refuses by
  name.
* Protective Magic (Lich, Mage, Archmage: Shield on "hit by an attack roll",
  ``spells.md``:4913), reachable once the Archmage's hits played: an attack
  roll refuses before any die unless no Reaction can answer (taken,
  Incapacitated, uses spent); damage with no attack roll is untouched.
* Legendary Resistance ("If the X fails a saving throw, it can choose to
  succeed instead", ``monsters-A-Z.md``:75) refuses only a save some die can
  fail.
* Relentless Endurance (``character-origins.md``:323) on a non-acting Orc:
  a Turn's later damage is judged on the earlier operations' summed bound.
* Champion Improved Critical (``classes.md``:4793) is untyped in C26 and
  refuses the Champion's own attack rolls only; Paladin and Ranger 2 style
  attacks play.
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
    DieSize,
)
from afterworlds.models.dnd5e_state import (
    ConditionInstance,
    Encounter,
    FeatSelection,
    GrantSource,
    HitPoints,
    InitiativeEntry,
    RecordChoice,
    SubjectReference,
    TurnCoordination,
    UsageCounter,
)
from afterworlds.models.enums import DiceHandling
from afterworlds.models.rpg import DiceResult
from afterworlds.pipeline.rpg import defense, mastery, mastery_legality, prose_holds
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.saves import prepare as prepare_save
from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state.coordination import StoredCoordination
from afterworlds.services.dnd5e_state.holdings import ItemInstance
from afterworlds.services.dnd5e_state.turn import TurnCharacter, TurnCreature
from tests.pipeline.rpg.test_adjudication_service import (
    _STORY_ID,
    _TURN_ID,
    _FakeProvider,
    _make_assembled,
    _make_session,
)
from tests.pipeline.rpg.test_creature_attacks import _bite
from tests.pipeline.rpg.test_masteries import _actor_turn_service
from tests.pipeline.rpg.test_masteries import _fighter as _mastery_fighter
from tests.pipeline.rpg.test_relentless_endurance_c24 import _orc
from tests.pipeline.rpg.test_weapon_attacks import (
    _attacker,
    _creature,
    _dice,
    _proposal,
    _refused,
    _run,
)
from tests.rpg_characters import item, srd_character
from tests.services.dnd5e_state.builders import legal_character, real_index


def _partial_fighter(*kinds: str, items: tuple[ItemInstance, ...]) -> TurnCharacter:
    """Fighter 1 choosing only *kinds* of its 3: the rest unmade."""
    return _mastery_fighter(*kinds, items=items, pad=False)


def _wielded(record: str) -> ItemInstance:
    return dataclasses.replace(item(f"equipment.weapons.{record}"), equipped=True)


CLUB, DAGGER, LONGBOW = _wielded("club"), _wielded("dagger"), _wielded("longbow")
STAFF = _wielded("quarterstaff")
ARROWS = item("equipment.adventuring_gear.arrows", quantity=20)


def _modifiers(record: Any) -> dict[str, Any]:
    return json.loads(record.modifiers_json)  # type: ignore[no-any-return]


def _shot(target: Any) -> Any:
    return _proposal(
        target,
        LONGBOW,
        range="within_normal_range",
        hostiles_within_5_feet=(),
        ammunition_item_id=ARROWS.item_id,
    )


# ---------------------------------------------------------------------------
# Weapon Mastery: an unmade choice
# ---------------------------------------------------------------------------


def test_an_unmade_mastery_refuses_an_attack_it_could_cover_before_any_die() -> None:
    """Fighter 1 chooses 3 kinds (classes.md:4727); one recorded (Dagger):
    a Club attack could have its Slow property, so it refuses MISSING_STATE
    naming the choice; the Dagger, covered, plays. (An Unarmed Strike in the
    Attack action is itself refused today, so it witnesses nothing.)"""
    fighter = _partial_fighter("dagger", items=(CLUB, DAGGER))
    wolf = _creature(hp=40)
    refusal = _refused(RefusalKind.MISSING_STATE, fighter, wolf, _proposal(wolf, CLUB))
    assert refusal.detail.startswith("Fighter Weapon Mastery has 2 weapon kind(s)")
    assert "equipment.weapons.club" in refusal.detail
    assert "make the choice on the sheet" in refusal.detail
    dagger = _run(
        fighter, wolf, _proposal(wolf, DAGGER, ability="dexterity"), _dice((15,), (3,))
    )
    assert dagger.outcome == "success"


def test_an_unmade_mastery_never_blocks_a_kind_the_rule_cannot_admit() -> None:
    """A Barbarian chooses Melee kinds only (classes.md:262): with one of two
    unmade, a Longbow shot plays (no pick could cover it); a Club refuses."""
    barbarian = legal_character(
        real_index(), "classes.barbarian", 1, hit_die=DieSize.D12
    )
    kept = tuple(
        (
            c.model_copy(update={"selected": c.selected[:1]})
            if c.source.record_key == "classes.barbarian.weapon_mastery"
            else c
        )
        for c in barbarian.choices or ()
    )
    state = barbarian.model_copy(update={"choices": kept})
    (open_choice,) = mastery_legality.choices(real_index(), state)
    assert open_choice.remaining == 1
    covered = {
        s.record_key for c in kept for s in c.selected if isinstance(s, RecordChoice)
    }
    character = srd_character(state, items=(CLUB, LONGBOW, ARROWS))
    wolf = _creature(hp=40)
    shot = _run(character, wolf, _shot(wolf), _dice((15,), (3,)))
    assert shot.outcome == "success"
    if "equipment.weapons.club" not in covered:
        _refused(RefusalKind.MISSING_STATE, character, wolf, _proposal(wolf, CLUB))


def test_the_sheets_repair_then_plays_the_attack_with_its_mastery() -> None:
    """The actionable repair: the sheet offers Club; chosen through
    ``mastery_legality.edited`` the same attack rolls and Slow applies."""
    fighter = _partial_fighter("dagger", items=(CLUB, DAGGER))
    index, state = fighter.index, fighter.stored.state
    assert index is not None
    key = next(
        o.key
        for c in mastery_legality.choices(index, state)
        for o in c.options
        if o.key.endswith(":equipment.weapons.club")
    )
    repaired, changes = mastery_legality.edited(index, state, (key,), ())
    assert changes
    character = srd_character(repaired, items=fighter.items, index=index)
    wolf = _creature(hp=40)
    # Slow is optional ("you can reduce its Speed"): selected here.
    record = _run(
        character, wolf, _proposal(wolf, CLUB, mastery=True), _dice((15,), (3,))
    )
    assert _modifiers(record)["mastery"]["mastery"] == "slow"


def test_a_complete_choice_plays_every_weapon() -> None:
    """Control: the builder's Fighter records all its kinds; nothing to ask."""
    state = legal_character(real_index(), "classes.fighter", 1, hit_die=DieSize.D10)
    assert mastery_legality.choices(real_index(), state) == ()
    fighter = srd_character(state, items=(CLUB,))
    wolf = _creature(hp=40)
    assert _run(fighter, wolf, _proposal(wolf, CLUB), _dice((15,), (3,))).outcome == (
        "success"
    )


def test_an_ordinary_turn_refuses_the_unmade_attack() -> None:
    """The delivered route: a Turn's Club attack is refused before any die;
    the same Turn with the covered Dagger rolls."""
    fighter = _partial_fighter("dagger", items=(CLUB, DAGGER))
    wolf = _creature(hp=40)
    with pytest.raises(AdjudicationRefusal) as caught:
        _actor_turn_service(fighter, [wolf], _proposal(wolf, CLUB))
    assert caught.value.kind is RefusalKind.MISSING_STATE
    assert "equipment.weapons.club" in caught.value.detail
    result, dice = _actor_turn_service(
        fighter, [wolf], _proposal(wolf, DAGGER, ability="dexterity")
    )
    assert dice.roll.call_args_list
    assert result.proposals


# ---------------------------------------------------------------------------
# Conditional creature defenses
# ---------------------------------------------------------------------------

ARCHMAGE = "monsters.mages.archmage"
FAMILIAR = "monsters.vampires.vampire_familiar"
HALF_DRAGON = "monsters.half_dragon.half_dragon"


@pytest.mark.parametrize("template", [ARCHMAGE, FAMILIAR, HALF_DRAGON])
def test_a_club_hit_damages_a_creature_whose_conditional_defense_cannot_apply(
    template: str,
) -> None:
    """Charmed Immunity changes no damage; the Half-Dragon's selected
    resistance is Acid, Cold, Fire, Lightning or Poison, never Bludgeoning.
    The Archmage's Protective Magic is spent, so no Reaction can answer
    (``test_protective_magic_*``)."""
    foe = _uses_spent(template) if template == ARCHMAGE else _creature(template, 80)
    assert defense.damage_responses(foe, DamageType.BLUDGEONING) == ()
    record = _run(_attacker(CLUB), foe, _proposal(foe, CLUB), _dice((19,), (3,)))
    damage = _modifiers(record)["damage"]
    assert record.outcome in ("success", "critical_success")
    assert damage["taken"] == damage["rolled"] > 0


def test_the_half_dragons_selected_resistance_still_refuses_its_vocabulary() -> None:
    foe = _creature(HALF_DRAGON, hp=80)
    for damage_type in (DamageType.FIRE, DamageType.POISON):
        with pytest.raises(AdjudicationRefusal) as caught:
            defense.damage_responses(foe, damage_type)
        assert "conditional defense (resistance)" in caught.value.detail
    assert defense.damage_responses(foe, DamageType.SLASHING) == ()


@pytest.mark.parametrize("template", [ARCHMAGE, FAMILIAR])
def test_the_conditional_charmed_immunity_refuses_charmed_by_name(
    template: str,
) -> None:
    """The condition side, unmasked by the damage fix: Charmed refuses naming
    the conditional Immunity, never applied or skipped silently; Prone is
    judged as before."""
    foe = _creature(template, hp=80)
    with pytest.raises(AdjudicationRefusal) as caught:
        defense.condition_immune(foe, ConditionKind.CHARMED)
    assert template in caught.value.detail and "charmed" in caught.value.detail
    assert defense.condition_immune(foe, ConditionKind.PRONE) is False


def test_a_charming_effect_on_the_archmage_still_refuses_before_any_die() -> None:
    """The Pirate's Enthralling Panache charms on a failed save (a typed
    save effect). On the Archmage it still refuses before any die, but on
    the entry's own unexecuted mechanics, which mask the conditional Charmed
    Immunity. (Corrected, combat30: the Sprite's roster-admitted Enchanting
    Bow does impose Charmed on a hit, and on the Archmage or Familiar it
    refuses by name before any die: ``test_m1_combat30.py``.)"""
    from afterworlds.models.enums import RollVisibility
    from afterworlds.models.rpg import CreatureSaveEffectSelection, RollProposal
    from tests.pipeline.rpg.test_creature_attacks import _medium_wizard, _ref

    pirate, archmage = _creature("monsters.pirates.pirate", 33), _creature(ARCHMAGE, 99)
    proposal = RollProposal(
        check_label="Enthralling Panache",
        subsystem_tag="save_effect",
        visibility=RollVisibility.SHOWN,
        operation="creature_save_effect",
        creature_save_effect=CreatureSaveEffectSelection(
            source=_ref(pirate),
            entry="Enthralling Panache",
            targets=(_ref(archmage),),
            enemies_in_area=(_ref(archmage),),
        ),
    )
    subjects = {("creature", str(c.subject_id)): c for c in (pirate, archmage)}
    with pytest.raises(AdjudicationRefusal) as caught:
        D20RulesSystemAdapter().require_supported(proposal, _medium_wizard(), subjects)
    assert "Enthralling Panache prints mechanics not executed" in caught.value.detail


def test_topple_on_the_archmage_plays() -> None:
    """A Topple (Prone, a Constitution save) on the Archmage: formerly held
    on its Charmed Immunity, now an ordinary save and its outcome (its
    Protective Magic spent, so no Reaction answers the hit)."""
    archmage = _uses_spent(ARCHMAGE)
    fighter = _partial_fighter("quarterstaff", items=(STAFF,))
    dice = _faces(20, 1)  # a Critical Hit; the save fails
    record = _run(fighter, archmage, _proposal(archmage, STAFF, mastery=True), dice)
    assert _modifiers(record)["mastery"]["save"]["ability"] == "constitution"
    assert any(e.operation == "apply_condition" for e in record.sheet_effects)


def _faces(*d20s: int) -> MagicMock:
    """Each d20 call takes the next face; other dice roll 3 each."""
    dice, faces = MagicMock(), iter(d20s)

    def roll(expression: str) -> DiceResult:
        if "d20" not in expression:
            return DiceResult(expression=expression, raw_rolls=(3,), chosen=3)
        face = next(faces)
        return DiceResult(expression=expression, raw_rolls=(face,), chosen=face)

    dice.roll.side_effect = roll
    return dice


# ---------------------------------------------------------------------------
# Protective Magic: Shield on being hit by an attack roll
# ---------------------------------------------------------------------------

MAGE, LICH = "monsters.mages.mage", "monsters.lich.lich"
PROTECTIVE = "Protective Magic"


def _countered(template: str, expended: int | None) -> TurnCreature:
    """*template* at 99 HP recording *expended* Protective Magic uses
    (``None``: no counters recorded)."""
    foe = _creature(template, hp=99)
    counters = (
        None
        if expended is None
        else (
            UsageCounter(
                counter_id=f"{template}/{PROTECTIVE}",
                source=GrantSource(record_key=template),
                maximum=3,
                expended=expended,
            ),
        )
    )
    state = foe.stored.state.model_copy(update={"usage_counters": counters})
    return dataclasses.replace(foe, stored=dataclasses.replace(foe.stored, state=state))


def _uses_spent(template: str) -> TurnCreature:
    return _countered(template, 3)


def _reaction_taken(actor: Any, target: Any) -> TurnCoordination:
    """*actor*'s begun encounter turn, *target*'s Reaction already taken."""
    it, them = mastery.reference(actor), mastery.reference(target)
    order = tuple(
        InitiativeEntry(subject=s, total=t) for s, t in ((it, 20), (them, 10))
    )
    document = TurnCoordination(encounter=Encounter(encounter_id=uuid4(), order=order))
    document, _ = coordination.apply_edge(document, "begin", it, begun_this_turn=False)
    document, _ = coordination.take_reaction(document, them)
    return document


def _held(refusal: AdjudicationRefusal, template: str) -> None:
    assert refusal.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert refusal.detail == (
        f"the target's {PROTECTIVE} can answer a hit by this attack roll with a "
        "Reaction and is not executable here"
    )
    assert template not in refusal.detail  # neither the stat block nor its uses


@pytest.mark.parametrize(
    ("template", "expended"), [(ARCHMAGE, 2), (MAGE, 0), (LICH, 3), (ARCHMAGE, None)]
)
def test_protective_magic_holds_a_weapon_hit_before_any_die(
    template: str, expended: int | None
) -> None:
    """Eligible: Shield (+5 AC, "including against the triggering attack",
    spells.md:4918) can turn the hit; untyped, it refuses before any die.
    The Lich's use is unlimited (monsters-A-Z.md:10715), so its spent counter
    rules nothing out; unrecorded counters leave a use possible."""
    foe = _countered(template, expended)
    _held(
        _refused(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            _attacker(CLUB),
            foe,
            _proposal(foe, CLUB),
        ),
        template,
    )


def test_protective_magic_holds_a_creatures_attack_before_any_die() -> None:
    """The creature route: a Giant Rat's Bite (no rider) on the Archmage,
    then the same with its Reaction taken (the Turn's coordination) or its
    uses spent, passes."""
    wolf, wizard = _creature("animals.giant_rat", hp=7), _attacker()
    for archmage, document, held in (
        (_countered(ARCHMAGE, 0), None, True),
        (_countered(ARCHMAGE, 0), "taken", False),
        (_uses_spent(ARCHMAGE), None, False),
    ):
        subjects = {("creature", str(c.subject_id)): c for c in (wolf, archmage)}
        bite = _bite(wolf, archmage)
        found = None if document is None else _reaction_taken(wolf, archmage)
        if held:
            with pytest.raises(AdjudicationRefusal) as caught:
                D20RulesSystemAdapter().require_supported(bite, wizard, subjects, found)
            _held(caught.value, ARCHMAGE)
        else:
            D20RulesSystemAdapter().require_supported(bite, wizard, subjects, found)


def test_protective_magic_is_silent_where_no_reaction_can_answer() -> None:
    """Inapplicable: the Archmage's Reaction is taken, it is Incapacitated
    (no Reactions), or its 3/Day are spent: the Club's hit deals its damage."""
    taken = _countered(ARCHMAGE, 0)
    down = ConditionInstance(
        instance_id="m1-pm-down",
        condition=ConditionKind.INCAPACITATED,
        visibility="visible",  # type: ignore[arg-type]
    )
    dazed = _countered(ARCHMAGE, 0)
    dazed = dataclasses.replace(
        dazed,
        stored=dataclasses.replace(
            dazed.stored,
            state=dazed.stored.state.model_copy(update={"conditions": (down,)}),
        ),
    )
    attacker = _attacker(CLUB)
    for foe, document in (
        (taken, _reaction_taken(attacker, taken)),
        (dazed, None),
        (_uses_spent(ARCHMAGE), None),
    ):
        record = D20RulesSystemAdapter().resolve_roll(
            _proposal(foe, CLUB),
            attacker,
            None,
            _dice((19,), (3,)),
            gm_cheating=False,
            subjects={("creature", str(foe.subject_id)): foe},
            coordination=document,
        )
        assert _modifiers(record)["damage"]["taken"] > 0


def test_an_ordinary_turn_refuses_the_hit_on_the_archmage_before_any_die() -> None:
    """The delivered route: a Turn's Club attack on an Archmage with its
    Protective Magic left refuses before any die; spent, the Turn rolls."""
    fighter = _mastery_fighter(items=(CLUB,))
    able = _countered(ARCHMAGE, 0)
    with pytest.raises(AdjudicationRefusal) as caught:
        _actor_turn_service(fighter, [able], _proposal(able, CLUB))
    assert PROTECTIVE in str(caught.value.__cause__ or caught.value)
    spent = _uses_spent(ARCHMAGE)
    result, dice = _actor_turn_service(fighter, [spent], _proposal(spent, CLUB))
    assert dice.roll.call_args_list and result.proposals


def test_a_weapon_attack_now_reads_a_character_targets_spent_reaction() -> None:
    """Changed with the hold's dependency: a character's Club on a Berserker
    10 (Retaliation, classes.md:365) refuses while its Reaction is unspent
    and, its Reaction taken in the Turn's coordination, rolls, as a
    creature's attack on it already did."""
    from tests.pipeline.rpg.test_c22_grant_runtime import _sheet

    berserker = _sheet(
        "classes.barbarian", 10, sub="classes.barbarian.path_of_the_berserker"
    )
    attacker = _attacker(CLUB)
    subjects = {("character", str(berserker.subject_id)): berserker}
    for document, held in ((None, True), (_reaction_taken(attacker, berserker), False)):
        dice = _dice((5,))  # a miss: the damage check is before the die
        call = (
            _proposal(berserker, CLUB),
            attacker,
            None,
            dice,
        )
        if held:
            with pytest.raises(AdjudicationRefusal, match="retaliation"):
                D20RulesSystemAdapter().resolve_roll(
                    *call, gm_cheating=False, subjects=subjects, coordination=document
                )
            assert dice.calls == []
        else:
            D20RulesSystemAdapter().resolve_roll(
                *call, gm_cheating=False, subjects=subjects, coordination=document
            )
            assert dice.calls


def test_damage_without_an_attack_roll_is_never_held() -> None:
    """Shield's trigger is a hit by an attack roll: a wyrmling's Acid Breath
    (a save) on the Archmage with every use left is checked as before."""
    from afterworlds.models.enums import RollVisibility
    from afterworlds.models.rpg import CreatureSaveEffectSelection, RollProposal
    from tests.pipeline.rpg.test_creature_attacks import _ref

    wyrmling = _countered("monsters.black_dragons.black_dragon_wyrmling", 0)
    archmage = _countered(ARCHMAGE, 0)
    breath = RollProposal(
        check_label="Acid Breath",
        subsystem_tag="save_effect",
        visibility=RollVisibility.SHOWN,
        operation="creature_save_effect",
        creature_save_effect=CreatureSaveEffectSelection(
            source=_ref(wyrmling), entry="Acid Breath", targets=(_ref(archmage),)
        ),
    )
    subjects = {("creature", str(c.subject_id)): c for c in (wyrmling, archmage)}
    D20RulesSystemAdapter().require_supported(breath, _attacker(), subjects)


def test_the_hold_reads_the_bound_entry_and_its_source() -> None:
    """The held entry is the bound one: C26 types it as a Reaction usage on
    the Mage and Archmage (3/Day) and not on the Lich; the pinned source
    names Shield, whose trigger is a hit by an attack roll."""
    from pathlib import Path

    from afterworlds.ingestion.mechanical.representation import (
        CreatureEntryUsageFact,
        EntrySection,
    )

    assert (
        dict.fromkeys((LICH, MAGE, ARCHMAGE), PROTECTIVE) == prose_holds.HIT_REACTIONS
    )
    for template in (MAGE, ARCHMAGE, LICH):
        typed = [
            (f.entry, f.uses)
            for f in defense.facts_of(real_index(), template)
            if isinstance(f, CreatureEntryUsageFact)
            and f.section is EntrySection.REACTION
        ]
        assert typed == ([] if template == LICH else [(PROTECTIVE, 3)])
    root = Path(__file__).resolve().parents[3] / "docs/sources/community"
    srd = root / "dnd-5e-srd-markdown"
    monsters = (srd / "monsters-A-Z.md").read_text(encoding="utf-8").splitlines()
    for line, name in ((10715, "lich"), (10817, "mage"), (10912, "archmage")):
        text = monsters[line - 1]
        assert f"_{PROTECTIVE}" in text and f"The {name} casts" in text
        assert "_Shield_" in text
    spells = (srd / "spells.md").read_text(encoding="utf-8").splitlines()
    assert "hit by an attack roll" in spells[4912]


# ---------------------------------------------------------------------------
# Legendary Resistance
# ---------------------------------------------------------------------------

TARRASQUE = "monsters.tarrasque.tarrasque"


def _save_modifier(template: str, ability: AbilityScore) -> int:
    holder = _creature(template, hp=300)
    from afterworlds.pipeline.rpg.saves import _creature as creature_save

    assert holder.index is not None
    return creature_save(holder, holder.index, ability, False)[0]


def test_legendary_resistance_refuses_only_a_save_a_die_can_fail() -> None:
    mod = _save_modifier(TARRASQUE, AbilityScore.CONSTITUTION)
    holder = _creature(TARRASQUE, hp=300)
    moot = prepare_save(holder, AbilityScore.CONSTITUTION, 1 + mod, "t", magical=False)
    assert moot.modifier == mod
    with pytest.raises(AdjudicationRefusal) as caught:
        prepare_save(holder, AbilityScore.CONSTITUTION, 2 + mod, "t", magical=False)
    assert "Legendary Resistance" in caught.value.detail


def test_the_narrowing_rests_on_the_only_typed_override_shape() -> None:
    """The narrowing assumes an override acts only on a failed save, choosing
    success: the schema can type nothing else, and every C26 override (32
    holders, all Legendary Resistance) is that. A schema widening fails here
    before it can be narrowed wrongly."""
    from afterworlds.ingestion.mechanical.representation import (
        CreatureSaveOverrideFact,
        SaveOverrideOutcome,
        SaveOverrideTrigger,
    )

    assert list(SaveOverrideTrigger) == [SaveOverrideTrigger.FAILED_SAVING_THROW]
    assert list(SaveOverrideOutcome) == [SaveOverrideOutcome.SUCCESS]
    index = real_index()
    entries = {
        (k, f.entry)
        for k in index.records
        if k.startswith("monsters.")
        for f in defense.facts_of(index, k)
        if isinstance(f, CreatureSaveOverrideFact)
    }
    assert len(entries) == 32 and {e for _, e in entries} == {"Legendary Resistance"}


def test_legendary_resistance_refuses_an_automatic_failure() -> None:
    """Paralyzed: a Dexterity save fails without a roll, so Legendary
    Resistance could answer it however low the DC."""
    from tests.pipeline.rpg.test_magic_resistance import _with_conditions

    holder = _with_conditions(_creature(TARRASQUE, hp=300), ConditionKind.PARALYZED)
    with pytest.raises(AdjudicationRefusal) as caught:
        prepare_save(holder, AbilityScore.DEXTERITY, 1, "t", magical=False)
    assert "Legendary Resistance" in caught.value.detail


def test_a_topple_the_tarrasque_cannot_fail_plays() -> None:
    """The delivered weapon route: Str 8 Fighter 1's Topple DC 9 (8 - 1 + 2)
    against the Tarrasque's Constitution save: no die can fail it, so
    Legendary Resistance has nothing to change and the save rolls."""
    tarrasque = _creature(TARRASQUE, hp=697)
    assert 1 + _save_modifier(TARRASQUE, AbilityScore.CONSTITUTION) >= 9
    fighter = _partial_fighter("quarterstaff", items=(STAFF,))
    record = _run(
        fighter,
        tarrasque,
        _proposal(tarrasque, STAFF, mastery=True),
        _faces(20, 1),  # a Critical Hit; the save's lowest face still succeeds
    )
    save = _modifiers(record)["mastery"]["save"]
    assert save["dc"] == 9
    assert not any(e.operation == "apply_condition" for e in record.sheet_effects)


# ---------------------------------------------------------------------------
# Relentless Endurance: a non-acting Orc in one Turn
# ---------------------------------------------------------------------------


def _bear_on(orc_ally: TurnCharacter) -> MagicMock:
    """A Brown Bear's Multiattack (Bite at most 19, then Claw at most 11:
    doubled dice on a Critical Hit) on *orc_ally*, a party member who is not
    the acting character: the route cannot ask its player."""
    bear = _creature("animals.brown_bear", hp=34)
    actor = _attacker()
    by_id = {str(s.subject_id): s for s in (bear, orc_ally)}
    refs = [
        SubjectReference(kind=k, subject_id=s.subject_id)  # type: ignore[arg-type]
        for k, s in (("creature", bear), ("character", actor), ("character", orc_ally))
    ]
    order = tuple(InitiativeEntry(subject=r, total=20 - i) for i, r in enumerate(refs))
    doc, _ = coordination.start_encounter(
        TurnCoordination(), order, encounter_id=uuid4()
    )
    doc, _ = coordination.apply_edge(doc, "begin", refs[0], begun_this_turn=False)
    proposals = [
        _bite(bear, orc_ally, entry=e, multiattack=True).model_dump(
            mode="json", exclude_none=True
        )
        for e in ("Bite", "Claw")
    ]
    dice = MagicMock()
    dice.roll.side_effect = lambda expression: DiceResult(
        expression=expression, raw_rolls=(2,), chosen=2
    )
    RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        subject_loader=lambda _story, ref: by_id[str(ref.subject_id)],
        coordination_loader=lambda _story: StoredCoordination(_STORY_ID, 1, doc),
    ).adjudicate(
        _make_assembled(),
        _make_session(DiceHandling.AI_ROLLS),
        actor,
        dice,
        provider=_FakeProvider(proposals),
        story_id=_STORY_ID,
        originating_turn_id=_TURN_ID,
    )
    return dice


def _orc_ally(current: int) -> TurnCharacter:
    hp = HitPoints(current=current, maximum=max(current, 40), temporary=0)
    return _orc(current, index=real_index(), hit_points=hp)


def test_a_multiattack_on_a_non_acting_orc_rolls_when_both_cannot_drop_it() -> None:
    """40 Hit Points: Bite (19) and Claw (11) together can't reach 0, so the
    Claw is no longer refused for following the Bite."""
    assert _bear_on(_orc_ally(40)).roll.call_args_list != []


def test_the_summed_bound_still_refuses_when_together_they_could_drop_it() -> None:
    """25 Hit Points: each alone passes, together (30) they can drop the Orc,
    and its player can't be asked: the Claw, judged on the 6 the Bite can
    leave, refuses before any die."""
    with pytest.raises(AdjudicationRefusal) as caught:
        _bear_on(_orc_ally(25))
    assert "relentless_endurance can answer this damage's drop" in caught.value.detail


def test_an_unknown_earlier_bound_keeps_the_later_turn_refusal() -> None:
    """With no bound recorded for the earlier operation (a route whose most
    is unknown), the later one is refused as before, never judged on the
    Turn's Hit Points."""
    from afterworlds.pipeline.rpg import orc

    real = orc.judging

    from contextlib import contextmanager

    @contextmanager
    def forgetting() -> Any:
        with real():
            yield {}

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(orc, "judging", forgetting)
        with pytest.raises(AdjudicationRefusal) as caught:
            _bear_on(_orc_ally(40))
    assert "an earlier operation of this turn" in caught.value.detail


# ---------------------------------------------------------------------------
# Champion Improved Critical; Paladin and Ranger styles
# ---------------------------------------------------------------------------

CHAMPION = "classes.fighter.champion"


def _champion(level: int, index: Any = None) -> TurnCharacter:
    index = index or real_index()
    state = legal_character(
        index, "classes.fighter", level, hit_die=DieSize.D10, subclass=CHAMPION
    )
    return srd_character(state, items=(CLUB,), index=index)


@pytest.mark.parametrize("level", [3, 7])
def test_a_champions_attack_refuses_on_improved_critical_alone(level: int) -> None:
    """Linked proof ID kept (#231). Untyped, as C26 recorded it (a progression
    entry only), Improved Critical's 19-20 can't execute: the Champion's own
    attack refuses before any die, naming only it (Superior Critical, level
    15, is not gained). The selected release types it (#231 M2 martial): the
    same attack plays, a 19 critical (test_m2_martial.py proves the rest)."""
    from tests.pipeline.rpg import c28_martial

    wolf = _creature(hp=40)
    untyped = c28_martial.untyped(
        real_index(), (f"{CHAMPION}.improved_critical", "improved_critical")
    )
    refusal = _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY,
        _champion(level, untyped),
        wolf,
        _proposal(wolf, CLUB),
    )
    assert refusal.detail.startswith("classes.fighter.champion.improved_critical can")
    played = _run(_champion(level), wolf, _proposal(wolf, CLUB), _dice((19,), (3,)))
    assert played.outcome == "critical_success"
    assert json.loads(played.modifiers_json)["critical_from"] == 19


def test_improved_critical_blocks_nothing_but_the_champions_attack() -> None:
    """Inapplicable: a Fighter 2's attack, the Champion's saves and AC, and a
    wolf's bite on the Champion all play."""
    wolf = _creature(hp=40)
    fighter = srd_character(
        legal_character(real_index(), "classes.fighter", 2, hit_die=DieSize.D10),
        items=(CLUB,),
    )
    assert _run(fighter, wolf, _proposal(wolf, CLUB), _dice((15,), (3,))).outcome == (
        "success"
    )
    champion = _champion(3)
    assert prepare_save(champion, AbilityScore.STRENGTH, 10, "t").modifier is not None
    assert defense.armor_class(champion).value > 0
    bite = D20RulesSystemAdapter().resolve_roll(
        _bite(wolf, champion),
        champion,
        None,
        _dice((15,), (3,)),
        False,
        {("creature", str(wolf.subject_id)): wolf},
    )
    assert bite.outcome in ("success", "failure")


@pytest.mark.parametrize("cls", ["classes.paladin", "classes.ranger"])
def test_a_paladin_or_ranger_2_archery_shot_adds_two(cls: str) -> None:
    """Fighting Style at level 2 (classes.md:5570 Paladin, :6345 Ranger
    sections): Archery's +2 on a Longbow shot, certified from the class's own
    style feature; without the feat, no +2."""
    index = real_index()
    source = GrantSource(
        record_key=f"{cls}.fighting_style", component_key="fighting_style"
    )
    base = legal_character(index, cls, 2, hit_die=DieSize.D10)
    styled = base.model_copy(
        update={
            "feats": (
                *(base.feats or ()),
                FeatSelection(feat_record_key="feats.archery", source=source),
            )
        }
    )
    wolf = _creature(hp=40)
    plain = _run(
        srd_character(base, items=(LONGBOW, ARROWS)),
        wolf,
        _shot(wolf),
        _dice((9,), (4,)),
    )
    shot = _run(
        srd_character(styled, items=(LONGBOW, ARROWS)),
        wolf,
        _shot(wolf),
        _dice((9,), (4,)),
    )
    assert shot.total == plain.total + 2
    provenance = _modifiers(shot)
    assert provenance["fighting_styles"] == ["feats.archery"]
    assert f"source:{source.record_key}" in provenance["templates"]
    assert "archery" not in _modifiers(plain)["breakdown"]
