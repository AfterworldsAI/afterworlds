"""CRD Issue 15d (#231 M1) — the four Fighting Style feats in play.

Source: ``feats.md``:85-107 (SRD 5.2.1). Archery: +2 to attack rolls with
Ranged weapons. Defense: +1 AC while wearing Light, Medium or Heavy armor.
Great Weapon Fighting: a 1 or 2 on a damage die of a Melee weapon held in two
hands (Two-Handed or Versatile) counts as 3. Two-Weapon Fighting: the Light
property's extra attack adds the ability modifier it would leave out.

A style is read only where its clause can change the roll in hand
(:func:`.grants.fighting_style`), so a held style never blocks a roll it
can't change. A binding that types none of the four (recorded C25: prose
only, and no feat choice on the style features) refuses every applicable
case by name before any die, and plays every inapplicable one.

Schema 38's real C26 facts (``representation.py``) are read here through
the real readers (:func:`.fighting_style.held_style_feats` included, never
patched). :func:`c26_index` is the selected, certified release (recorded
C26) itself, asserted to type the contract's facts; nothing is injected, and
every character here is built on it. The negative controls that remove or
rewrite those facts are in ``test_fighting_style_controls.py``.
"""

from __future__ import annotations

import dataclasses
import functools
import json
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import (
    ArmorCategory,
    ArmoredArmorClassBonusFact,
    ComponentReference,
    DamageDieFloorFact,
    ExtraAttackAbilityDamageFact,
    FightingStyleFeatChoiceFact,
    FightingStyleFeatFact,
    ProgressionReference,
    RangeClass,
    WeaponAttackRollBonusFact,
    WeaponProperty,
)
from afterworlds.models.dnd5e_state import FeatSelection, GrantSource
from afterworlds.models.enums import RollPurpose
from afterworlds.pipeline.rpg import attacks, defense, grants
from afterworlds.pipeline.rpg.capability import (
    CERTIFIED_RELEASE,
    AdjudicationRefusal,
    RefusalKind,
)
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.holdings import ItemInstance
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.rpg.test_creature_attacks import _bite
from tests.pipeline.rpg.test_creature_attacks import _resolve as _resolve_bite
from tests.pipeline.rpg.test_masteries import _actor_turn_service
from tests.pipeline.rpg.test_masteries import _fighter as _mastery_fighter
from tests.pipeline.rpg.test_weapon_attacks import (
    _afflicted,
    _attacker,
    _creature,
    _dice,
    _proposal,
    _refused,
    _run,
    hands_for,
)
from tests.rpg_characters import item, srd_character
from tests.services.dnd5e_state.builders import real_index, with_legal_grants

ARCHERY, DEFENSE = grants.ARCHERY, grants.DEFENSE
GWF, TWF = grants.GREAT_WEAPON_FIGHTING, grants.TWO_WEAPON_FIGHTING
FIGHTER = "classes.fighter"
STYLE = GrantSource(
    record_key="classes.fighter.fighting_style", component_key="fighting_style"
)
CHAMPION = "classes.fighter.champion"
CH_STYLE = GrantSource(
    record_key="classes.fighter.champion.additional_fighting_style",
    component_key="additional_fighting_style",
)

#: The printed values (feats.md:89, :95, :101, :107).
PRINTED = {ARCHERY: 2, DEFENSE: 1, GWF: 3, TWF: 1}

#: Schema 38's facts, as ``contracts.md`` rev 3 §1 states them.
CONTRACT: dict[str, Any] = {
    ARCHERY: WeaponAttackRollBonusFact(bonus=2, range_class=RangeClass.RANGED),
    DEFENSE: ArmoredArmorClassBonusFact(
        bonus=1,
        while_wearing=(ArmorCategory.LIGHT, ArmorCategory.MEDIUM, ArmorCategory.HEAVY),
    ),
    GWF: DamageDieFloorFact(
        faces_at_most=2,
        treated_as=3,
        range_class=RangeClass.MELEE,
        held_with_two_hands=True,
        weapon_properties_any_of=(WeaponProperty.TWO_HANDED, WeaponProperty.VERSATILE),
        optional=True,
    ),
    TWF: ExtraAttackAbilityDamageFact(
        of=ComponentReference(
            record_key="equipment.weapons.light", component_key="light"
        )
    ),
}

_C26: dict[tuple[str, str], Any] = {
    **{(f, f.removeprefix("feats.")): CONTRACT[f] for f in CONTRACT},
    **{(f, "category"): FightingStyleFeatFact() for f in CONTRACT},
    (STYLE.record_key, "fighting_style"): FightingStyleFeatChoiceFact(
        count=1,
        gain_levels=ProgressionReference(entitlement_key=STYLE.record_key),
        replaceable_on_class_level_gain=True,
    ),
    (CH_STYLE.record_key, "additional_fighting_style"): FightingStyleFeatChoiceFact(
        count=1,
        gain_levels=ProgressionReference(entitlement_key=CH_STYLE.record_key),
        replaceable_on_class_level_gain=False,
    ),
}


def _facts(index: AuthorityIndex, at: tuple[str, str]) -> tuple[Any, ...]:
    found = index.component(*at)
    assert found is not None, at
    return tuple(f.fact for f in found.facts)


@functools.cache
def c26_index() -> AuthorityIndex:
    """The selected release (recorded C26) itself, asserted to type each of
    C26's style facts exactly as the contract states them."""
    index = real_index()
    for at, fact in _C26.items():
        assert [f for f in _facts(index, at) if type(f) is type(fact)] == [fact], at
    return index


#: The binding characters are built on: the selected C26 unless a test (a
#: control) sets another.
_BINDING: dict[str, AuthorityIndex] = {}


def _wielded(record: str) -> ItemInstance:
    return dataclasses.replace(item(f"equipment.{record}"), equipped=True)


CLUB, DAGGER = _wielded("weapons.club"), _wielded("weapons.dagger")
GREATSWORD, LONGSWORD = _wielded("weapons.greatsword"), _wielded("weapons.longsword")
LONGBOW = _wielded("weapons.longbow")
CHAIN_MAIL, SHIELD = _wielded("armor.chain_mail"), _wielded("armor.shield")
ARROWS = item("equipment.adventuring_gear.arrows", quantity=20)


def _styled(
    character: TurnCharacter, *feats: str, source: GrantSource = STYLE
) -> TurnCharacter:
    """*character*, on the test's binding, with *feats* taken through
    *source* (the Fighter's Fighting Style)."""
    state = character.stored.state
    picks = tuple(FeatSelection(feat_record_key=f, source=source) for f in feats)
    state = state.model_copy(update={"feats": (*(state.feats or ()), *picks)})
    index = _BINDING.get("index") or c26_index()
    return srd_character(state, items=character.items, index=index)


def _fighter(*feats: str, items: tuple[ItemInstance, ...] = ()) -> TurnCharacter:
    """A Fighter 1 (Str 8, Dex 14, its legal weapon and armor training; Dagger
    mastery) holding *feats* by its Fighting Style."""
    fighter = _mastery_fighter("dagger", items=items)
    state = with_legal_grants(fighter.index, fighter.stored.state)  # type: ignore[arg-type]
    return _styled(srd_character(state, items=items, index=fighter.index), *feats)


@pytest.fixture
def typed() -> AuthorityIndex:
    """The selected C26, which every character here is built on."""
    return c26_index()


def test_the_selected_binding_is_the_contract() -> None:
    typed = c26_index()
    assert typed.binding.mechanical_projection_uuid == CERTIFIED_RELEASE[2]
    for at, fact in _C26.items():
        assert [f for f in _facts(typed, at) if type(f) is type(fact)] == [fact]


@pytest.mark.parametrize("feat", sorted(PRINTED))
def test_style_value_reads_the_contract_facts(feat: str) -> None:
    assert grants._style_value(CONTRACT[feat]) == PRINTED[feat]
    assert grants._style_typed(c26_index(), feat) == PRINTED[feat]


def _shot(attacker: TurnCharacter, target: Any, **facts: Any) -> Any:
    return _proposal(
        target,
        LONGBOW,
        range="within_normal_range",
        hostiles_within_5_feet=(),
        ammunition_item_id=ARROWS.item_id,
        **facts,
    )


def _provenance(record: Any) -> dict[str, Any]:
    return json.loads(record.modifiers_json)  # type: ignore[no-any-return]


def _key(subject: Any) -> tuple[str, str]:
    return attacks.subject_key(subject)


def test_an_invented_style_never_adds_and_never_blocks_an_inapplicable_attack(
    typed: AuthorityIndex,
) -> None:
    """A Wizard citing the Fighter's style (not held: the sheet's finding,
    ``mastery_legality``): its club attack plays; its bow shot, where Archery
    would apply, refuses naming it before any die (never +2)."""
    wolf = _creature(hp=40)
    wizard = _styled(_attacker(CLUB, LONGBOW, ARROWS), ARCHERY)
    record = _run(wizard, wolf, _proposal(wolf, CLUB), _dice((15,), (2,)))
    assert record.outcome == "success"
    refusal = _refused(RefusalKind.INVALID_SELECTION, wizard, wolf, _shot(wizard, wolf))
    assert ARCHERY in refusal.detail


def test_a_style_feat_through_another_feat_choice_takes_the_generic_check(
    typed: AuthorityIndex,
) -> None:
    """Archery recorded through a Fighter's Ability Score Improvement ("or
    another feat of your choice for which you qualify"): not a style
    feature's pick, so the generic feat check judges it; on this binding it
    can't certify a style feat's eligibility and refuses naming it, never a
    silent omission."""
    wolf = _creature(hp=40)
    fighter = _fighter(items=(LONGBOW, ARROWS))
    asi = GrantSource(
        record_key="classes.fighter.ability_score_improvement",
        component_key="ability_score_improvement",
    )
    state = fighter.stored.state.model_copy(
        update={"feats": (FeatSelection(feat_record_key=ARCHERY, source=asi),)}
    )
    other = srd_character(state, items=fighter.items, index=fighter.index)
    with pytest.raises(AdjudicationRefusal) as caught:
        _run(other, wolf, _shot(other, wolf), _dice((15,), (4,)))
    assert ARCHERY in caught.value.detail


# ---------------------------------------------------------------------------
# The selected C26: each style's legal application and its boundaries
# ---------------------------------------------------------------------------


def test_archery_adds_to_a_ranged_weapon_attack_roll(typed: AuthorityIndex) -> None:
    wolf = _creature(hp=40)
    plain = _fighter(items=(LONGBOW, ARROWS))
    archer = _fighter(ARCHERY, items=(LONGBOW, ARROWS))
    base = _run(plain, wolf, _shot(plain, wolf), _dice((9,), (4,)))
    shot = _run(archer, wolf, _shot(archer, wolf), _dice((9,), (4,)))
    assert shot.total == base.total + 2
    provenance = _provenance(shot)
    assert provenance["breakdown"]["archery"] == 2
    assert provenance["fighting_styles"] == [ARCHERY]
    assert f"source:{ARCHERY}" in provenance["templates"]
    # The +2 decides a hit against the Wolf's AC 12: a 7 (+ Dex 2 + PB 2 = 11)
    # misses plainly and hits (13) with Archery.
    assert _run(plain, wolf, _shot(plain, wolf), _dice((7,), (4,))).outcome == (
        "failure"
    )
    assert _run(archer, wolf, _shot(archer, wolf), _dice((7,), (4,))).outcome == (
        "success"
    )


def test_archery_with_advantage_and_on_a_critical(typed: AuthorityIndex) -> None:
    wolf = _afflicted(_creature(hp=60), "restrained")  # attacks against: Advantage
    archer = _fighter(ARCHERY, items=(LONGBOW, ARROWS))
    dice = _dice((3, 20), (8, 8))
    record = _run(archer, wolf, _shot(archer, wolf), dice)
    assert dice.calls == ["2d20kh1", "2d8"]  # Critical: the d8 doubled
    assert record.outcome == "critical_success"
    assert _provenance(record)["breakdown"]["archery"] == 2


def test_archery_never_touches_a_thrown_melee_weapon_or_a_melee_attack(
    typed: AuthorityIndex,
) -> None:
    wolf = _creature(hp=40)
    archer = _fighter(ARCHERY, items=(DAGGER, CLUB))
    thrown = _proposal(
        wolf,
        DAGGER,
        thrown=True,
        range="within_normal_range",
        ability="dexterity",
        hostiles_within_5_feet=(),
    )
    for proposal in (thrown, _proposal(wolf, CLUB)):
        provenance = _provenance(_run(archer, wolf, proposal, _dice((15,), (2,))))
        assert "archery" not in provenance["breakdown"]


def test_defense_adds_to_an_armored_ac_on_and_off_turn(typed: AuthorityIndex) -> None:
    plain = defense.armor_class(_fighter(items=(CHAIN_MAIL,)))
    held = defense.armor_class(_fighter(DEFENSE, items=(CHAIN_MAIL,)))
    assert held.value == plain.value + 1 and held.breakdown["defense"] == 1
    assert f"source:{DEFENSE}" in held.authorities
    # A Shield alone is not armor; unarmored, nothing changes.
    for items in ((SHIELD,), ()):
        assert defense.armor_class(_fighter(DEFENSE, items=items)).value == (
            defense.armor_class(_fighter(items=items)).value
        )
    # A wolf's bite (off-turn) is compared with the raised AC.
    wolf = _creature()
    guarded = _fighter(DEFENSE, items=(CHAIN_MAIL,))
    record = _resolve_bite(
        _bite(wolf, guarded), guarded, {_key(wolf): wolf}, _dice((10,), (3,))
    )
    assert record.dc == held.value


def test_an_invented_defense_never_adds(typed: AuthorityIndex) -> None:
    """A Wizard citing the Fighter's style: in armor it refuses naming
    Defense (never +1); unarmored, nothing to read."""
    with pytest.raises(AdjudicationRefusal) as caught:
        defense.armor_class(_styled(_attacker(CHAIN_MAIL), DEFENSE))
    assert DEFENSE in caught.value.detail
    assert defense.armor_class(_styled(_attacker(), DEFENSE)).value == (
        defense.armor_class(_attacker()).value
    )


def test_great_weapon_fighting_counts_low_damage_dice_as_three(
    typed: AuthorityIndex,
) -> None:
    wolf = _creature(hp=60)
    fighter = _fighter(GWF, items=(GREATSWORD,))
    record = _run(fighter, wolf, _proposal(wolf, GREATSWORD), _dice((15,), (1, 2)))
    provenance = _provenance(record)
    assert provenance["damage_rolls"] == [1, 2]  # raw faces preserved
    assert provenance["damage_counted"] == [3, 3]
    assert provenance["damage"]["rolled"] == 3 + 3 - 1  # Str 8
    assert provenance["fighting_styles"] == [GWF]


def test_great_weapon_fighting_counts_every_critical_die(typed: AuthorityIndex) -> None:
    wolf = _creature(hp=60)
    fighter = _fighter(GWF, items=(GREATSWORD,))
    dice = _dice((20, 20), (1, 6, 2, 4))
    record = _run(fighter, wolf, _proposal(wolf, GREATSWORD), dice)
    # Str 8 under Heavy's 13: Disadvantage; a 20 still crits, dice doubled.
    assert dice.calls == ["2d20kl1", "4d6"]
    provenance = _provenance(record)
    assert provenance["damage_counted"] == [3, 6, 3, 4]
    assert provenance["damage"]["rolled"] == 16 - 1


def test_great_weapon_fighting_needs_two_hands_on_a_versatile_weapon(
    typed: AuthorityIndex,
) -> None:
    wolf = _creature(hp=60)
    fighter = _fighter(GWF, items=(LONGSWORD,))
    one = _run(fighter, wolf, _proposal(wolf, LONGSWORD), _dice((15,), (2,)))
    assert _provenance(one)["damage"]["rolled"] == 2 - 1  # 1d8, no GWF
    two = _run(
        fighter,
        wolf,
        _proposal(wolf, LONGSWORD, two_handed=True),
        _dice((15,), (2,)),
    )
    assert _provenance(two)["damage_counted"] == [3]  # 1d10, held two-handed


def test_great_weapon_fighting_refuses_a_total_that_hides_the_faces(
    typed: AuthorityIndex,
) -> None:
    """A physically reported total (no faces) can't be counted die by die;
    of a single die, the total is its face."""
    from unittest.mock import MagicMock

    from afterworlds.models.rpg import DiceResult

    def reported(total: int) -> MagicMock:
        dice = MagicMock()
        dice.roll.side_effect = lambda e: DiceResult(
            expression=e,
            raw_rolls=(15,) if "d20" in e else (),
            chosen=15 if "d20" in e else total,
        )
        return dice

    wolf = _creature(hp=60)
    fighter = _fighter(GWF, items=(GREATSWORD, LONGSWORD))
    with pytest.raises(AdjudicationRefusal) as caught:
        _run(fighter, wolf, _proposal(wolf, GREATSWORD), reported(5))
    assert caught.value.kind is RefusalKind.MISSING_STATE
    assert GWF in caught.value.detail
    single = _run(
        fighter, wolf, _proposal(wolf, LONGSWORD, two_handed=True), reported(2)
    )
    assert _provenance(single)["damage_counted"] == [3]
    assert _provenance(single)["damage"]["rolled"] == 3 - 1


@pytest.mark.parametrize(
    ("d20", "damage", "counted"),
    [((15, 15), (1, 2), [3, 3]), ((20, 20), (1, 6, 2, 4), [3, 6, 3, 4])],
    ids=["hit", "critical"],
)
def test_great_weapon_fighting_in_a_sequence_direct_and_resumed(
    typed: AuthorityIndex,
    d20: tuple[int, ...],
    damage: tuple[int, ...],
    counted: list[int],
) -> None:
    """The real dice path (``SequenceDice``): the recorded damage step keeps
    the raw faces and their own total; the damage applied counts them under
    the style; replaying the accepted steps (a resumed turn) draws nothing
    and applies the same damage. On a Critical Hit every doubled die
    counts."""
    from uuid import uuid4

    from afterworlds.models.rpg import (
        DiceResult,
        PlayerRollTermResult,
        RawPlayerRollSubmission,
        RollProposal,
    )
    from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
    from afterworlds.pipeline.rpg.sequence import _validate_roll
    from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
    from afterworlds.pipeline.rpg.steps import SequenceDice, raw_values_required
    from tests.pipeline.rpg.test_adjudication_service import _STORY_ID
    from tests.pipeline.rpg.test_turn_sequencing import actor_turn

    wolf = _creature(hp=60)
    fighter = _fighter(GWF, items=(GREATSWORD,))
    service = RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        subject_loader=lambda _story, _ref: wolf,
        coordination_loader=actor_turn(fighter),
    )
    proposal = RollProposal.model_validate(
        _proposal(wolf, GREATSWORD).model_dump(mode="json", exclude_none=True)
    )
    prepared = service.prepare_turn(_STORY_ID, fighter, [proposal])

    class Backend:
        def roll(self, expression: str) -> DiceResult:
            faces = d20 if "d20" in expression else damage
            return DiceResult(
                expression=expression,
                raw_rolls=faces,
                chosen=min(faces) if "d20" in expression else sum(faces),
            )

    sequence_id, actor = uuid4(), ("character", str(fighter.subject_id))
    dice = SequenceDice(Backend(), sequence_id, actor, player_rolls=False)
    records: list[Any] = []
    service.resolve_turn(prepared, False, dice, records)
    (damage_step,) = [
        s.roll
        for s in dice.new_steps
        if s.roll is not None and s.roll.snapshot.purpose is RollPurpose.DAMAGE
    ]
    assert tuple(damage_step.result.raw_rolls) == damage  # raw, as rolled
    assert damage_step.result.chosen == sum(damage)
    # Its stored instruction asks a player for each face, never a total.
    assert damage_step.snapshot.faces_counted and raw_values_required(
        damage_step.snapshot
    )
    provenance = json.loads(records[0].modifiers_json)
    assert provenance["damage_rolls"] == list(damage)
    assert provenance["damage_counted"] == counted
    assert provenance["damage"]["rolled"] == sum(counted) - 1  # Str 8

    rolls: dict[int, list[Any]] = {}
    for step in dice.new_steps:
        if step.roll is not None:
            rolls.setdefault(step.roll.snapshot.operation_index, []).append(step.roll)

    class NoDice:
        def roll(self, expression: str) -> DiceResult:
            raise AssertionError(f"replay drew {expression}")

    replay = SequenceDice(NoDice(), sequence_id, actor, False, rolls=rolls)
    again: list[Any] = []
    service.resolve_turn(prepared, False, replay, again)
    assert replay.new_steps == []
    resumed = json.loads(again[0].modifiers_json)
    assert resumed["damage"] == provenance["damage"]
    assert resumed["damage_rolls"] == list(damage)
    assert resumed["damage_counted"] == counted

    # A player's physical dice, as the browser reports them: each face,
    # validated against the stored instruction, then resumed.
    faces = tuple(reversed(damage))
    (term,) = damage_step.snapshot.terms
    reported = _validate_roll(
        damage_step.snapshot,
        RawPlayerRollSubmission(
            source="physical_self_report",
            pending_roll_request_id=uuid4(),
            expected_instruction_revision=damage_step.snapshot.instruction_revision,
            term_results=(PlayerRollTermResult(term_id=term.term_id, values=faces),),
        ),
    )
    assert tuple(reported.result.raw_rolls) == faces
    op = damage_step.snapshot.operation_index
    rolls[op] = [reported if r is damage_step else r for r in rolls[op]]
    player = SequenceDice(NoDice(), sequence_id, actor, False, rolls=rolls)
    theirs: list[Any] = []
    service.resolve_turn(prepared, False, player, theirs)
    assert player.new_steps == []
    played = json.loads(theirs[0].modifiers_json)
    assert played["damage_rolls"] == list(faces)
    assert played["damage_counted"] == [max(f, 3) for f in faces]
    assert played["damage"]["rolled"] == sum(counted) - 1


@pytest.mark.parametrize("extra", ["light", "nick"])
def test_two_weapon_fighting_on_the_extra_attack_alone(
    typed: AuthorityIndex, extra: str
) -> None:
    """The dagger's extra attack resolved by the adapter (Dex +2)."""
    wolf = _creature(hp=60)
    hands = hands_for(CLUB, DAGGER)
    proposal = _proposal(wolf, DAGGER, extra=extra, ability="dexterity", hands=hands)
    rolled = []
    for feats in ((), (TWF,)):
        fighter = _fighter(*feats, items=(CLUB, DAGGER))
        rolled.append(_provenance(_run(fighter, wolf, proposal, _dice((15,), (3,)))))
    assert [p["damage"]["rolled"] for p in rolled] == [3, 3 + 2]
    assert rolled[1]["fighting_styles"] == [TWF]


@pytest.mark.parametrize("extra", ["light", "nick"])
def test_two_weapon_fighting_adds_the_modifier_to_lights_extra_attack(
    typed: AuthorityIndex, extra: str
) -> None:
    """An ordinary turn: a club, then the dagger's extra attack (Dex +2)."""
    hands = hands_for(CLUB, DAGGER)

    def second(feats: tuple[str, ...]) -> dict[str, Any]:
        wolf = _creature(hp=60)
        fighter = _fighter(*feats, items=(CLUB, DAGGER))
        result, _ = _actor_turn_service(
            fighter,
            [wolf],
            _proposal(wolf, CLUB, hands=hands),
            _proposal(wolf, DAGGER, extra=extra, ability="dexterity", hands=hands),
        )
        return json.loads(result.proposals[1].modifiers_json)  # type: ignore[no-any-return]

    plain, styled = second(()), second((TWF,))
    assert plain["damage"]["rolled"] == 3  # 1d4 (3); Light leaves +2 out
    assert styled["damage"]["rolled"] == 3 + 2
    assert styled["fighting_styles"] == [TWF]


def test_two_weapon_fighting_is_not_asked_when_the_modifier_is_already_in() -> None:
    """With Str -1 the Light extra attack already adds it: nothing to apply,
    so the style is not read (a binding that types none plays it too:
    ``test_fighting_style_controls``)."""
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


def test_two_styles_apply_together(typed: AuthorityIndex) -> None:
    """Archery and Defense on one Fighter: a Champion 7's second style, cited
    to Additional Fighting Style. Both cited to the Fighter's one-feat
    feature hold neither (the sheet's finding), and refuse where they
    apply."""
    wolf = _creature(hp=40)
    items = (LONGBOW, ARROWS, CHAIN_MAIL)
    state = _champion(7, (ARCHERY, STYLE), (DEFENSE, CH_STYLE))
    both = srd_character(state, items=items, index=typed)
    # A Champion's own attacks refuse on Improved Critical (unexecuted here),
    # so its Archery is read through the reader the attack calls.
    archery = grants.fighting_style(typed, state, ARCHERY)
    assert archery is not None and archery[0] == 2
    held = defense.armor_class(both)
    assert held.breakdown["defense"] == 1
    assert f"source:{CH_STYLE.record_key}" in held.authorities
    bite = _resolve_bite(
        _bite(wolf, both), both, {_key(wolf): wolf}, _dice((10,), (3,))
    )
    assert bite.dc == held.value
    assert f"target_source:{CH_STYLE.record_key}" in _provenance(bite)["templates"]
    over = _fighter(ARCHERY, DEFENSE, items=items)
    with pytest.raises(AdjudicationRefusal) as caught:
        defense.armor_class(over)
    assert caught.value.kind is RefusalKind.INVALID_SELECTION


def test_removing_the_style_reader_is_detected(
    typed: AuthorityIndex, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Controlled negative: bypass the reader and the applicable case loses
    its bonus, which the comparison above detects."""
    monkeypatch.setattr(attacks, "fighting_style", lambda *_a: None)
    wolf = _creature(hp=40)
    archer = _fighter(ARCHERY, items=(LONGBOW, ARROWS))
    record = _run(archer, wolf, _shot(archer, wolf), _dice((15,), (4,)))
    assert "archery" not in _provenance(record)["breakdown"]


# ---------------------------------------------------------------------------
# Certification: a style rests on its feat, its feature and the progression
# ---------------------------------------------------------------------------

_RESTS_ON = {f"source:{k}" for k in (STYLE.record_key, FIGHTER)}


def test_a_held_style_certifies_its_feat_feature_and_class(
    typed: AuthorityIndex,
) -> None:
    """Archery and Defense rest on the feat, on the style feature whose
    choice makes the feat held, and on the class whose progression gains
    the feature (cert.md #2): each is in the result's templates, on the
    attack and on the AC a wolf's bite is compared with."""
    wolf = _creature(hp=40)
    archer = _fighter(ARCHERY, items=(LONGBOW, ARROWS))
    shot = _provenance(_run(archer, wolf, _shot(archer, wolf), _dice((15,), (4,))))
    assert {f"source:{ARCHERY}", *_RESTS_ON} <= set(shot["templates"])
    guarded = _fighter(DEFENSE, items=(CHAIN_MAIL,))
    held = defense.armor_class(guarded)
    assert {f"source:{DEFENSE}", *_RESTS_ON} <= set(held.authorities)
    bite = _resolve_bite(
        _bite(wolf, guarded), guarded, {_key(wolf): wolf}, _dice((10,), (3,))
    )
    templates = set(_provenance(bite)["templates"])
    assert {f"target_source:{DEFENSE}", *(f"target_{k}" for k in _RESTS_ON)} <= (
        templates
    )
    # Control: no style held, the style feature is not read.
    plain = defense.armor_class(_fighter(items=(CHAIN_MAIL,)))
    assert f"source:{STYLE.record_key}" not in plain.authorities


@pytest.mark.parametrize("overridden", [STYLE.record_key, FIGHTER, ARCHERY, DEFENSE])
def test_an_override_of_what_a_style_rests_on_refuses_it(
    typed: AuthorityIndex, overridden: str
) -> None:
    """The reader itself: an override of the style feature (say a
    ``count: 2`` admitting a second style), of the class whose progression
    gains it, or of the feat is not the certified authority, and refuses
    naming it; an override of another style's feat changes nothing. (In
    play ``classes.fighter`` is also certified by the Fighter's training,
    so only this direct call tells the progression's certification apart.)"""
    changed = dataclasses.replace(typed, overridden=frozenset({overridden}))
    for feat in (ARCHERY, DEFENSE):
        state = _fighter(feat).stored.state
        if overridden in (STYLE.record_key, FIGHTER, feat):
            with pytest.raises(AdjudicationRefusal) as caught:
                grants.fighting_style(changed, state, feat)
            assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION
            assert overridden in caught.value.detail
        else:
            assert grants.fighting_style(changed, state, feat) == (
                grants.fighting_style(typed, state, feat)
            )
    # Control: no style held, nothing is read, whatever was changed.
    assert grants.fighting_style(changed, _fighter().stored.state, ARCHERY) is None


def test_an_overridden_style_feature_refuses_in_play_only_where_it_applies(
    typed: AuthorityIndex, monkeypatch: pytest.MonkeyPatch
) -> None:
    """In play: the Archer's shot and the Defender's armored AC refuse before
    any die; the Archer's club attack and the Defender unarmored play."""
    changed = dataclasses.replace(typed, overridden=frozenset({STYLE.record_key}))
    monkeypatch.setitem(_BINDING, "index", changed)
    wolf = _creature(hp=40)
    archer = _fighter(ARCHERY, items=(LONGBOW, ARROWS, CLUB))
    dice = _dice((15,), (4,))
    with pytest.raises(AdjudicationRefusal) as caught:
        _run(archer, wolf, _shot(archer, wolf), dice)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION
    dice.roll.assert_not_called()
    club = _run(archer, wolf, _proposal(wolf, CLUB), _dice((15,), (2,)))
    assert club.outcome == "success"
    with pytest.raises(AdjudicationRefusal) as caught:
        defense.armor_class(_fighter(DEFENSE, items=(CHAIN_MAIL,)))
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION
    assert defense.armor_class(_fighter(DEFENSE)).value == (
        defense.armor_class(_fighter()).value
    )


def _champion(level: int, *picks: tuple[str, GrantSource]) -> Any:
    from afterworlds.ingestion.mechanical.representation import DieSize
    from tests.services.dnd5e_state.builders import legal_character

    state = legal_character(c26_index(), FIGHTER, level, hit_die=DieSize.D10)
    (fighter,) = state.classes or ()
    return state.model_copy(
        update={
            "classes": (fighter.model_copy(update={"subclass_record_key": CHAMPION}),),
            "feats": tuple(
                FeatSelection(feat_record_key=f, source=s) for f, s in picks
            ),
        }
    )


def test_a_champions_second_style_certifies_its_own_feature() -> None:
    """Champion 7's Additional Fighting Style: a subclass feature gained by
    its own progression entry, so the second style rests on it and on the
    class; at Fighter 6 it is not gained, and the pick refuses by name."""
    index = c26_index()
    picks = ((GWF, STYLE), (ARCHERY, CH_STYLE))
    held = grants.fighting_style(index, _champion(7, *picks), ARCHERY)
    assert held is not None
    assert held[0] == 2
    assert set(held[1]) == {
        f"source:{ARCHERY}",
        f"source:{CH_STYLE.record_key}",
        f"source:{FIGHTER}",
    }
    first = grants.fighting_style(index, _champion(7, *picks), GWF)
    assert first is not None and f"source:{STYLE.record_key}" in first[1]
    with pytest.raises(AdjudicationRefusal) as caught:
        grants.fighting_style(index, _champion(6, *picks), ARCHERY)
    assert caught.value.kind is RefusalKind.INVALID_SELECTION
    assert ARCHERY in caught.value.detail


# ---------------------------------------------------------------------------
# A player's damage roll: faces, not a total, where Great Weapon Fighting counts
# ---------------------------------------------------------------------------


def _damage_snapshot(expression: str, *, faces_counted: bool) -> Any:
    from uuid import uuid4

    from afterworlds.pipeline.rpg.dice import RollRequest
    from afterworlds.pipeline.rpg.steps import build_snapshot

    return build_snapshot(
        expression,
        RollRequest(
            purpose=RollPurpose.DAMAGE,
            roller=("character", str(uuid4())),
            label="Greatsword damage",
            faces_counted=faces_counted,
        ),
        sequence_id=uuid4(),
        operation=0,
        die=1,
        revision=1,
    )


@pytest.mark.parametrize(
    ("expression", "faces_counted", "required"),
    [
        ("2d6", True, True),
        ("4d6", True, True),  # a Critical Hit's doubled dice
        ("1d10", True, False),  # one die: its total is its face
        ("2d6", False, False),  # no style: a total stays acceptable
    ],
    ids=["gwf-2d6", "gwf-critical-4d6", "gwf-single-die", "unstyled-2d6"],
)
def test_the_api_asks_for_faces_before_accepting_a_total(
    expression: str, faces_counted: bool, required: bool
) -> None:
    """The stored instruction decides (``sequence._validate_roll``): a
    reported total is refused, before anything is accepted, only for
    several dice whose faces Great Weapon Fighting counts."""
    from uuid import uuid4

    from afterworlds.models.rpg import PhysicalAggregateRollSubmission
    from afterworlds.pipeline.rpg.sequence import (
        PendingRollInvalidAggregateError,
        _validate_roll,
    )
    from afterworlds.pipeline.rpg.steps import raw_values_required

    snapshot = _damage_snapshot(expression, faces_counted=faces_counted)
    assert raw_values_required(snapshot) is required
    count = int(expression.split("d")[0])
    total = PhysicalAggregateRollSubmission(
        source="physical_self_report",
        pending_roll_request_id=uuid4(),
        expected_instruction_revision=1,
        reported_aggregate=count * 2,
    )
    if required:
        with pytest.raises(PendingRollInvalidAggregateError):
            _validate_roll(snapshot, total)
    else:
        assert _validate_roll(snapshot, total).result.chosen == count * 2


def test_only_a_great_weapon_fighting_damage_roll_asks_for_faces(
    typed: AuthorityIndex, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only the damage roll whose faces the style counts is described with
    ``faces_counted``: the attack roll and an unstyled damage roll keep
    accepting a total."""
    described: list[Any] = []
    real = attacks.request

    def spy(dice: Any, expression: str, request: Any) -> Any:
        described.append((request.purpose, request.faces_counted))
        return real(dice, expression, request)

    monkeypatch.setattr(attacks, "request", spy)
    wolf = _creature(hp=60)
    for feats in ((GWF,), ()):
        _run(
            _fighter(*feats, items=(GREATSWORD,)),
            wolf,
            _proposal(wolf, GREATSWORD),
            _dice((15,), (1, 2)),
        )
    assert described == [
        (RollPurpose.ATTACK, False),
        (RollPurpose.DAMAGE, True),
        (RollPurpose.ATTACK, False),
        (RollPurpose.DAMAGE, False),
    ]
