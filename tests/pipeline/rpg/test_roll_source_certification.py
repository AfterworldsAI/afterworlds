"""CRD Issue 15d (#231): the sources a roll's proficiency rests on.

Which grant gives a proficiency (a background, a class's Core Traits or
multiclass traits, a subclass feature) and which feature's Weapon Mastery
choice covers a weapon are subject-specific authority, outside every
operation's pinned fingerprint. A check, save or weapon attack that uses one
certifies its source per subject (``certify_template``) and records the
digest; a real override of that source refuses before any die, while rolls
that do not use it are unaffected.
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import (
    SKILL_ABILITY,
    AbilityScore,
    DieSize,
)
from afterworlds.models.dnd5e_state import (
    GrantSource,
    HitPointGain,
    RecordChoice,
    SavingThrowGrant,
)
from afterworlds.pipeline.rpg import advancement
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import (
    MANIFEST,
    AdjudicationRefusal,
    Operation,
    RefusalKind,
    certify,
    certify_template,
)
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.holdings import ItemInstance
from tests.pipeline.rpg import test_masteries as mastery_tests
from tests.pipeline.rpg import test_weapon_attacks as attack_tests
from tests.pipeline.rpg.test_bounded_checks import _op, _refused, _resolve
from tests.pipeline.rpg.test_creature_effects import _breath, _dice, _wyrmling
from tests.pipeline.rpg.test_order_check_bonus import _prose_replaced
from tests.pipeline.rpg.test_proficiency_legality import _multiclass
from tests.rpg_characters import item, srd_character
from tests.services.dnd5e_state.builders import (
    SAGE,
    complete_character,
    legal_character,
    real_index,
)

LORE = "classes.bard.college_of_lore"


def _check(ability: str, skill: str) -> Any:
    return _op("difficulty_check", ability=ability, skill=skill, difficulty="easy")


def _digest(record: str) -> str:
    return certify_template(real_index(), record)


def _unchanged_fingerprint(changed: AuthorityIndex, operation: Operation) -> None:
    """The override leaves the operation's pinned fingerprint as accepted, so
    only the per-subject certification can catch it."""
    assert certify(operation, changed).fingerprint == MANIFEST[operation].fingerprint


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------


def test_a_proficient_check_records_its_grant_source() -> None:
    """The level-3 Wizard's History proficiency is the Sage background's."""
    record, dice = _resolve(
        srd_character(), 10, proposal=_check("intelligence", "history")
    )
    dice.roll.assert_called_once_with("1d20")
    provenance = json.loads(record.modifiers_json)
    assert "proficiency_bonus" in provenance["breakdown"]
    assert provenance["authorities"] == {f"source:{SAGE}": _digest(SAGE)}


def test_an_override_of_the_grant_source_refuses_the_check_it_decides() -> None:
    changed = _prose_replaced(SAGE, "skill_proficiencies")
    _unchanged_fingerprint(changed, Operation.DIFFICULTY_CHECK)
    refusal = _refused(
        RefusalKind.INCOMPATIBLE_CERTIFICATION,
        srd_character(index=changed),
        _check("intelligence", "history"),
    )
    assert SAGE in refusal.detail
    # A check no grant decides still rolls under the same override.
    record, dice = _resolve(
        srd_character(index=changed),
        10,
        proposal=_check("intelligence", "investigation"),
    )
    dice.roll.assert_called_once_with("1d20")
    assert "authorities" not in json.loads(record.modifiers_json)


def test_a_lore_bonus_proficiency_check_still_refuses_on_a_contributor() -> None:
    """Boundary: Bonus Proficiencies are now admitted (held through their
    eligibility), but a Lore Bard 3's checks still refuse on an unexecuted
    contributor (Jack of All Trades; Peerless Skill is not gained until 14)
    before any proficiency is read, so no check rests on them yet."""
    index = real_index()
    state = legal_character(index, "classes.bard", 3, hit_die=DieSize.D8, subclass=LORE)
    feature = f"{LORE}.bonus_proficiencies"
    skill = next(
        g.skill
        for g in state.skill_proficiencies or ()
        if g.source.record_key == feature
    )
    refusal = _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY,
        srd_character(state),
        _check(SKILL_ABILITY[skill].value, skill.value),
    )
    assert "can contribute to this check" in refusal.detail
    assert "jack_of_all_trades" in refusal.detail, refusal.detail


# ---------------------------------------------------------------------------
# Saves
# ---------------------------------------------------------------------------


def _rogue(index: AuthorityIndex | None = None) -> Any:
    """A level-1 Rogue proficient in Dexterity saves by its Core Traits."""
    base = complete_character(real_index(), "classes.rogue", 1)
    save = SavingThrowGrant(
        ability=AbilityScore.DEXTERITY,
        source=GrantSource(record_key="classes.rogue", component_key="core_traits"),
    )
    return srd_character(
        base.model_copy(update={"saving_throw_proficiencies": (save,)}), index=index
    )


def test_a_proficient_save_records_its_grant_source() -> None:
    dragon, rogue = _wyrmling(), _rogue()
    record = D20RulesSystemAdapter().resolve_roll(
        _breath(dragon, rogue),
        rogue,
        None,
        _dice([2]),
        False,
        {("creature", str(dragon.subject_id)): dragon},
    )
    [target] = json.loads(record.modifiers_json)["targets"]
    assert target["save"]["breakdown"]["proficiency_bonus"] == 2
    assert target["save"]["authorities"] == {
        "source:classes.rogue": _digest("classes.rogue")
    }


def test_an_override_of_the_save_source_refuses_before_any_die() -> None:
    changed = _prose_replaced("classes.rogue", "core_traits")
    dragon, rogue = _wyrmling(), _rogue(changed)
    dice = _dice([2])
    with pytest.raises(AdjudicationRefusal) as caught:
        D20RulesSystemAdapter().resolve_roll(
            _breath(dragon, rogue),
            rogue,
            None,
            dice,
            False,
            {("creature", str(dragon.subject_id)): dragon},
        )
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION
    assert "classes.rogue" in caught.value.detail
    dice.roll.assert_not_called()


# ---------------------------------------------------------------------------
# Weapon attacks and Weapon Mastery
# ---------------------------------------------------------------------------

FEATURE = "classes.fighter.weapon_mastery"


ENTRY = "classes.fighter.as_a_multiclass_character"


def _worn(record: str) -> ItemInstance:
    return dataclasses.replace(item(record), equipped=True)


LEATHER, SHIELD = _worn("equipment.armor.leather_armor"), _worn(
    "equipment.armor.shield"
)


def _wizard_fighter(index: AuthorityIndex | None = None, **kw: Any) -> Any:
    """Wizard 1 then Fighter 1: Simple weapons by the Wizard's Core Traits;
    Martial weapons, Light and Medium armor and Shields by the Fighter's
    multiclass traits only."""
    state = _multiclass("classes.wizard", "classes.fighter", DieSize.D10)
    return srd_character(state, index=index, **kw)


def _fighter(index: AuthorityIndex | None = None) -> Any:
    fighter = mastery_tests._fighter("mace", items=(mastery_tests.MACE,))
    return dataclasses.replace(fighter, index=index) if index else fighter


def test_a_mastery_attack_records_its_feature_and_weapon_source() -> None:
    wolf = attack_tests._creature(hp=40)
    record = attack_tests._run(
        _fighter(),
        wolf,
        attack_tests._proposal(wolf, mastery_tests.MACE),
        attack_tests._dice((15,), (3,)),
    )
    provenance = json.loads(record.modifiers_json)
    assert provenance["mastery"]["mastery"] == "sap"
    templates = provenance["templates"]
    assert templates[f"feature:{FEATURE}"] == _digest(FEATURE)
    assert templates["source:classes.fighter"] == _digest("classes.fighter")
    assert f"creature:{wolf.subject_id}" in templates


def test_an_override_of_the_weapon_grant_source_refuses_the_attack() -> None:
    changed = _prose_replaced("classes.fighter", "core_traits")
    _unchanged_fingerprint(changed, Operation.WEAPON_ATTACK)
    wolf = attack_tests._creature(hp=40)
    refusal = attack_tests._refused(
        RefusalKind.INCOMPATIBLE_CERTIFICATION,
        _fighter(changed),
        wolf,
        attack_tests._proposal(wolf, mastery_tests.MACE),
    )
    assert "classes.fighter" in refusal.detail


def test_nicks_extra_attack_records_the_mastery_feature() -> None:
    wolf = attack_tests._creature(hp=60)
    club, dagger = attack_tests.CLUB, mastery_tests.DAGGER
    fighter = mastery_tests._fighter("dagger", items=(club, dagger))
    hands = attack_tests.hands_for(club, dagger)
    result, _ = mastery_tests._actor_turn_service(
        fighter,
        [wolf],
        attack_tests._proposal(wolf, club, hands=hands),
        attack_tests._proposal(
            wolf, dagger, extra="nick", ability="strength", hands=hands
        ),
    )
    first, second = result.proposals
    assert f"feature:{FEATURE}" not in json.loads(first.modifiers_json)["templates"]
    templates = json.loads(second.modifiers_json)["templates"]
    assert templates[f"feature:{FEATURE}"] == _digest(FEATURE)


def test_an_override_of_the_mastery_feature_refuses_the_attack_it_decides() -> None:
    wolf = attack_tests._creature(hp=40)
    proposal = attack_tests._proposal(wolf, mastery_tests.MACE)
    # Any override of the feature's only component moves its schema, so the
    # recorded choice already refuses as made under another schema.
    replaced = _prose_replaced(FEATURE, "weapon_mastery")
    _unchanged_fingerprint(replaced, Operation.WEAPON_ATTACK)
    refusal = attack_tests._refused(
        RefusalKind.INVALID_SELECTION, _fighter(replaced), wolf, proposal
    )
    assert "another schema" in refusal.detail
    # An override of the record that leaves that component is caught by the
    # certification.
    overridden = dataclasses.replace(real_index(), overridden=frozenset({FEATURE}))
    _unchanged_fingerprint(overridden, Operation.WEAPON_ATTACK)
    refusal = attack_tests._refused(
        RefusalKind.INCOMPATIBLE_CERTIFICATION, _fighter(overridden), wolf, proposal
    )
    assert FEATURE in refusal.detail


def test_a_multiclass_entry_grant_certifies_its_entry_record() -> None:
    """A Wizard who entered Fighter is proficient with a Longsword only by
    the Fighter's multiclass traits: that record is the certified source."""
    sword = mastery_tests._wielded("longsword")
    wolf = attack_tests._creature(hp=40)
    proposal = attack_tests._proposal(wolf, sword)
    record = attack_tests._run(
        _wizard_fighter(items=(sword,)),
        wolf,
        proposal,
        attack_tests._dice((15,), (3,)),
    )
    provenance = json.loads(record.modifiers_json)
    assert "proficiency_bonus" in provenance["breakdown"]
    assert provenance["templates"][f"source:{ENTRY}"] == _digest(ENTRY)
    changed = _prose_replaced(ENTRY, "as_a_multiclass_character")
    _unchanged_fingerprint(changed, Operation.WEAPON_ATTACK)
    attack_tests._refused(
        RefusalKind.INCOMPATIBLE_CERTIFICATION,
        _wizard_fighter(changed, items=(sword,)),
        wolf,
        proposal,
    )


def test_an_attack_using_no_mastery_certifies_only_its_weapon_source() -> None:
    """The Wizard's Club attack uses no mastery; its Simple weapon grant is
    the only source certified."""
    wolf = attack_tests._creature()
    record = attack_tests._run(
        attack_tests._attacker(attack_tests.CLUB),
        wolf,
        attack_tests._proposal(wolf),
        attack_tests._dice((15,), (3,)),
    )
    templates = json.loads(record.modifiers_json)["templates"]
    assert {k for k in templates if not k.startswith("creature:")} == {
        "source:classes.wizard"
    }


# ---------------------------------------------------------------------------
# Armor and Shield training
# ---------------------------------------------------------------------------


def test_worn_armor_training_is_certified_where_it_spares_the_penalty() -> None:
    """The Wizard/Fighter's Light armor training is the Fighter's multiclass
    traits'; it spares a Club attack and a Dexterity save the untrained-armor
    Disadvantage, so both rest on that record, and an override refuses."""
    wolf = attack_tests._creature(hp=40)
    club = attack_tests.CLUB
    proposal = attack_tests._proposal(wolf, club)
    record = attack_tests._run(
        _wizard_fighter(items=(club, LEATHER)),
        wolf,
        proposal,
        attack_tests._dice((15,), (3,)),
    )
    provenance = json.loads(record.modifiers_json)
    assert provenance["disadvantage_sources"] == []
    assert {k for k in provenance["templates"] if k.startswith("source:")} == {
        "source:classes.wizard",
        f"source:{ENTRY}",
    }
    dragon, worn = _wyrmling(), _wizard_fighter(items=(LEATHER,))
    record = D20RulesSystemAdapter().resolve_roll(
        _breath(dragon, worn),
        worn,
        None,
        _dice([2]),
        False,
        {("creature", str(dragon.subject_id)): dragon},
    )
    [target] = json.loads(record.modifiers_json)["targets"]
    assert target["save"]["authorities"] == {f"source:{ENTRY}": _digest(ENTRY)}
    changed = _prose_replaced(ENTRY, "as_a_multiclass_character")
    attack_tests._refused(
        RefusalKind.INCOMPATIBLE_CERTIFICATION,
        _wizard_fighter(changed, items=(club, LEATHER)),
        wolf,
        proposal,
    )


def test_a_shielded_targets_ac_records_its_shield_training() -> None:
    from tests.pipeline.rpg import test_creature_attacks as creature_tests

    wolf = attack_tests._creature()
    target = _wizard_fighter(items=(SHIELD,))
    record = creature_tests._resolve(
        creature_tests._bite(wolf, target),
        target,
        creature_tests._subjects(wolf),
        attack_tests._dice((18,), (3,)),
    )
    provenance = json.loads(record.modifiers_json)
    assert "shield" in provenance["ac_breakdown"]
    assert provenance["templates"][f"target_source:{ENTRY}"] == _digest(ENTRY)


# ---------------------------------------------------------------------------
# Tool checks and contests
# ---------------------------------------------------------------------------


def test_a_proficient_tool_check_records_its_grant_source() -> None:
    from tests.pipeline.rpg import test_bounded_checks as bounded

    proposal = _op(
        "tool_check",
        check_identity="/".join(bounded.THIEVES),
        tool_activity="pick_a_lock",
    )
    holding = bounded._holding(bounded.THIEVES)
    state = bounded._rogue_with_tools()
    record, _ = _resolve(srd_character(state, items=holding), 10, proposal=proposal)
    authorities = json.loads(record.modifiers_json)["authorities"]
    assert authorities == {"source:classes.rogue": _digest("classes.rogue")}
    changed = _prose_replaced("classes.rogue", "core_traits")
    _refused(
        RefusalKind.INCOMPATIBLE_CERTIFICATION,
        srd_character(state, items=holding, index=changed),
        proposal,
    )


def test_a_contest_side_records_its_grant_source() -> None:
    from tests.pipeline.rpg import test_contests as contests

    wizard, wolf = contests._wizard(), contests._creature(contests.WOLF)
    record = contests._resolve(
        wizard,
        wolf,
        contests._contest(
            wizard, wolf, i=("intelligence", "history"), r=("strength", None)
        ),
        10,
        10,
    )
    initiator = json.loads(record.modifiers_json)["initiator"]
    assert initiator["templates"] == {
        f"source:{SAGE}": certify_template(contests.s1_index(), SAGE)
    }


# ---------------------------------------------------------------------------
# Barbarian 1 entered on the level-up path, then played
# ---------------------------------------------------------------------------

BARBARIAN = "classes.barbarian"
BARBARIAN_MASTERY = f"{BARBARIAN}.weapon_mastery"
BARBARIAN_ENTRY = f"{BARBARIAN}.as_a_multiclass_character"
FLAIL = mastery_tests._wielded("flail")
#: Flail (Martial Melee, Sap) and Handaxe (Simple Melee, Vex).
PICKS = ("equipment.weapons.flail", "equipment.weapons.handaxe")


def _entered_barbarian(first: str, *before: Any) -> Any:
    """*first* 1 (Strength 13, Intelligence 13) gains Barbarian 1 through
    ``advancement.gained_state`` with *PICKS*, after recording *before*,
    which replaces any choice the builder made at the same source."""
    index = real_index()
    base = legal_character(index, first, 1)
    assert base.ability_scores is not None
    replaced = {(c.source.record_key, c.source.component_key) for c in before}
    kept = tuple(
        c
        for c in base.choices or ()
        if (c.source.record_key, c.source.component_key) not in replaced
    )
    state = base.model_copy(
        update={
            "ability_scores": base.ability_scores.model_copy(
                update={"strength": 13, "intelligence": 13}
            ),
            "choices": (*kept, *before),
            "experience_points": 300,
            "hit_point_gains": (HitPointGain(method="level_1"),),
        }
    )
    assert advancement.gain_refusal(index, state, BARBARIAN) is None
    return advancement.gained_state(
        index, state, BARBARIAN, HitPointGain(method="fixed"), PICKS
    )


def _sap_turn(actor: Any, wolf: Any) -> Any:
    result, dice = mastery_tests._actor_turn_service(
        actor, [wolf], attack_tests._proposal(wolf, FLAIL)
    )
    [record] = result.proposals
    return json.loads(record.modifiers_json), dice


def test_a_barbarian_mastery_attack_after_entry_certifies_its_feature() -> None:
    """A Wizard who entered Barbarian on the level-up path attacks with a
    Flail through the adjudication turn service: Sap is used by Barbarian's
    own recorded choice, and the attack carries that feature's digest and
    the multiclass traits' Martial grant digest. An override of either record
    refuses before any die; an attack using neither still rolls."""
    entered = _entered_barbarian("classes.wizard")
    wolf = attack_tests._creature(hp=40)
    provenance, _ = _sap_turn(srd_character(entered, items=(FLAIL,)), wolf)
    assert provenance["mastery"]["mastery"] == "sap"
    assert "proficiency_bonus" in provenance["breakdown"]
    templates = provenance["templates"]
    assert templates[f"feature:{BARBARIAN_MASTERY}"] == _digest(BARBARIAN_MASTERY)
    assert templates[f"source:{BARBARIAN_ENTRY}"] == _digest(BARBARIAN_ENTRY)
    assert [k for k in templates if k.startswith("feature:")] == [
        f"feature:{BARBARIAN_MASTERY}"
    ]
    proposal = attack_tests._proposal(wolf, FLAIL)
    for changed in (
        dataclasses.replace(real_index(), overridden=frozenset({BARBARIAN_MASTERY})),
        _prose_replaced(BARBARIAN_ENTRY, "as_a_multiclass_character"),
    ):
        _unchanged_fingerprint(changed, Operation.WEAPON_ATTACK)
        attack_tests._refused(
            RefusalKind.INCOMPATIBLE_CERTIFICATION,
            srd_character(entered, items=(FLAIL,), index=changed),
            wolf,
            proposal,
        )
    # A Club (Simple, not chosen) uses neither record: it still rolls under
    # the feature's override, resting on the Wizard's own Simple grant.
    club = attack_tests.CLUB
    overridden = dataclasses.replace(
        real_index(), overridden=frozenset({BARBARIAN_MASTERY})
    )
    record = attack_tests._run(
        srd_character(entered, items=(club,), index=overridden),
        wolf,
        attack_tests._proposal(wolf, club),
        attack_tests._dice((15,), (3,)),
    )
    templates = json.loads(record.modifiers_json)["templates"]
    assert {k for k in templates if not k.startswith("creature:")} == {
        "source:classes.wizard"
    }


def test_overlapping_class_mastery_choices_stay_separate_and_count_once() -> None:
    """A Fighter who chose the Flail for Fighter's Weapon Mastery and then
    chose it again on entering Barbarian keeps both choices as recorded; the
    Flail's Sap applies once, and the attack certifies both features."""
    from tests.services.dnd5e_state.builders import choice

    index = real_index()
    fighter_choice = choice(
        index,
        "fighter-wm",
        FEATURE,
        "weapon_mastery",
        *(
            RecordChoice(record_key=f"equipment.weapons.{k}")
            for k in ("flail", "dagger", "mace")
        ),
    )
    entered = _entered_barbarian("classes.fighter", fighter_choice)
    sources = [c.source.record_key for c in entered.choices or ()]
    assert sources.count(FEATURE) == 1 and sources.count(BARBARIAN_MASTERY) == 1
    provenance, _ = _sap_turn(
        srd_character(entered, items=(FLAIL,)), attack_tests._creature(hp=40)
    )
    assert provenance["mastery"]["mastery"] == "sap"
    templates = provenance["templates"]
    assert {k: v for k, v in templates.items() if k.startswith("feature:")} == {
        f"feature:{FEATURE}": _digest(FEATURE),
        f"feature:{BARBARIAN_MASTERY}": _digest(BARBARIAN_MASTERY),
    }
