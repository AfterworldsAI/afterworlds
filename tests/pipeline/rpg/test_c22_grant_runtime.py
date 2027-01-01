"""#231 M1 (CRD Issue 15d): the C22 typed grants at runtime, and the
holder-wide damage refusals narrowed where they cannot apply."""

from __future__ import annotations

import dataclasses
import json
import re
from pathlib import Path
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    ConditionKind,
    DamageResponseKind,
    DamageTerm,
    DamageType,
    DiceExpression,
    DieSize,
    ProgressionEntryFact,
)
from afterworlds.models.dnd5e_state import (
    ConditionInstance,
    DamageResponseGrant,
    GrantSource,
    HitPoints,
    InitiativeEntry,
    OriginSelection,
    SubjectReference,
    TurnCoordination,
)
from afterworlds.models.enums import DiceHandling
from afterworlds.models.rpg import DiceResult
from afterworlds.pipeline.rpg import damage, defense, falls, spatial_turn
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal
from afterworlds.pipeline.rpg.grants import ability_score
from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state.coordination import StoredCoordination
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.rpg.test_adjudication_service import (
    _STORY_ID,
    _TURN_ID,
    _FakeProvider,
    _make_assembled,
    _make_session,
)
from tests.pipeline.rpg.test_creature_attacks import _bite
from tests.pipeline.rpg.test_falls_c24 import as_c23
from tests.pipeline.rpg.test_rage import _with_facts, selected_index
from tests.pipeline.rpg.test_weapon_attacks import (
    CLUB,
    _attacker,
    _creature,
    _dice,
    _proposal,
    _run,
    _wielded,
)
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.builders import legal_character

REPO = Path(__file__).resolve().parents[3]


def _sheet(
    cls: str,
    level: int,
    *,
    sub: str | None = None,
    species: str | None = None,
    items: tuple[str, ...] = (),
    **update: object,
) -> TurnCharacter:
    """A legal *cls* *level* (the builder's Elf, or *species*: its walk Speed
    then cited from that species, 30 feet as each one used here grants)."""
    index = selected_index()
    state = legal_character(index, cls, level, subclass=sub)
    if species is not None:
        record = f"character_origins.{species}"
        update["species"] = OriginSelection(record_key=record)
        update.setdefault(
            "speeds",
            tuple(
                s.model_copy(
                    update={
                        "source": GrantSource(record_key=record, component_key="speed")
                    }
                )
                for s in state.speeds or ()
            ),
        )
    return srd_character(
        state.model_copy(update=update),
        items=tuple(_wielded(k) for k in items),
        index=index,
    )


def _speeds(character: TurnCharacter) -> tuple[int, int, int]:
    priced = spatial_turn.price_character(character)
    assert priced is not None
    profile = priced[0]
    assert profile.held is None
    return profile.walk_ft, profile.climb_ft, profile.swim_ft


def _base(character: TurnCharacter) -> int:
    profile = spatial_turn.profile_from_state(
        str(character.sheet_id), character.stored.state
    )
    assert profile is not None
    return profile.walk_ft


def test_fast_movement_adds_ten_feet_unless_in_heavy_armor() -> None:
    bare = _sheet("classes.barbarian", 5)
    plate = _sheet("classes.barbarian", 5, items=("equipment.armor.plate_armor",))
    plated = _strength(plate, 15)  # Plate's Strength requirement met
    assert _speeds(bare)[0] == _base(bare) + 10
    assert _speeds(plated)[0] == _base(plated)
    assert _speeds(_sheet("classes.barbarian", 4))[0] == _base(bare)


def test_unarmored_movement_follows_monk_level_and_lapses_with_a_shield() -> None:
    monk2, monk6 = _sheet("classes.monk", 2), _sheet("classes.monk", 6)
    shielded = _sheet("classes.monk", 6, items=("equipment.armor.shield",))
    assert _speeds(monk2)[0] == _base(monk2) + 10
    assert _speeds(monk6)[0] == _base(monk6) + 15
    assert _speeds(shielded)[0] == _base(shielded)


def test_climber_and_roving_give_climb_and_swim_equal_to_speed() -> None:
    thief = _sheet("classes.rogue", 3, sub="classes.rogue.thief")
    walk, climb, _ = _speeds(thief)
    assert climb == walk == _base(thief)
    ranger = _sheet("classes.ranger", 6)
    walk, climb, swim = _speeds(ranger)
    assert walk == _base(ranger) + 10
    assert climb == swim == walk


def test_a_recorded_response_its_typed_grant_explains_plays() -> None:
    """A Dwarf sheet recording Dwarven Resilience's Poison Resistance plays;
    the same entry on a Human is not explained and refuses."""
    recorded = DamageResponseGrant(
        damage_type=DamageType.POISON,
        response=DamageResponseKind.RESISTANCE,
        source=GrantSource(
            record_key="character_origins.dwarf", component_key="dwarven_resilience"
        ),
    )
    dwarf = _sheet("classes.wizard", 3, species="dwarf", damage_responses=(recorded,))
    assert defense.damage_responses(dwarf, DamageType.POISON) == (
        DamageResponseKind.RESISTANCE,
    )
    human = _sheet("classes.wizard", 3, species="human", damage_responses=(recorded,))
    with pytest.raises(AdjudicationRefusal, match="recorded poison damage response"):
        defense.damage_responses(human, DamageType.POISON)


def _orc(current: int, temporary: int = 0) -> TurnCharacter:
    character = _sheet("classes.wizard", 3, species="orc")
    hp = character.stored.state.hit_points
    assert hp is not None
    hit_points = hp.model_copy(update={"current": current, "temporary": temporary})
    return srd_character(
        character.stored.state.model_copy(update={"hit_points": hit_points}),
        index=character.index,
    )


@pytest.mark.parametrize(
    ("current", "temporary", "most", "refused"),
    [
        (5, 0, 4, False),  # can never reach 0
        (5, 0, 5, True),
        (5, 2, 6, False),  # Temporary Hit Points absorb first
        (5, 0, None, True),  # the route does not know its most
        (0, 0, None, False),  # already at 0: no drop to answer
    ],
)
def test_relentless_endurance_refuses_only_damage_that_could_drop_the_orc(
    current: int, temporary: int, most: int | None, refused: bool
) -> None:
    orc = _orc(current, temporary)
    if refused:
        with pytest.raises(AdjudicationRefusal, match="relentless_endurance"):
            damage.preflight(orc, DamageType.SLASHING, most=most)
    else:
        damage.preflight(orc, DamageType.SLASHING, most=most)


def test_an_actual_drop_to_zero_still_refuses_at_the_seam() -> None:
    with pytest.raises(AdjudicationRefusal, match="relentless_endurance"):
        damage.take_damage(_orc(5), 5, DamageType.SLASHING, critical=False)
    assert (
        damage.take_damage(_orc(5), 4, DamageType.SLASHING, critical=False).taken == 4
    )


def _term(dice: DiceExpression | None, constant: int | None = None) -> DamageTerm:
    return DamageTerm(
        average=None,
        dice=dice,
        constant=constant,
        addends=(),
        damage_type=DamageType.SLASHING,
        damage_type_by_choice=None,
    )


def test_most_damage_doubles_dice_on_a_possible_critical_only() -> None:
    bite = _term(DiceExpression(2, DieSize.D6, 3))
    assert damage.most_damage([bite]) == 27
    assert damage.most_damage([bite], critical=False) == 15
    assert damage.most_damage([bite, _term(None, 4)], critical=False) == 19
    runtime = dataclasses.replace(bite, addends=(object(),))  # type: ignore[arg-type]
    assert damage.most_damage([runtime]) is None


def test_a_spent_reaction_answers_nothing() -> None:
    berserker = _sheet(
        "classes.barbarian", 10, sub="classes.barbarian.path_of_the_berserker"
    )
    with pytest.raises(AdjudicationRefusal, match="retaliation"):
        damage.preflight(berserker, DamageType.SLASHING)
    damage.preflight(berserker, DamageType.SLASHING, reaction_spent=True)
    assert damage.reaction_gone(None, berserker) is False


def _bear_turn(
    target: TurnCharacter,
    *,
    spent: bool = False,
    hidden: bool = False,
    dice: MagicMock | None = None,
) -> MagicMock:
    """A Brown Bear's Multiattack (Bite, then Claw) on *target* through the
    adjudication service, in an encounter where *target*'s Reaction is
    *spent*, shown or *hidden*; every d20 misses. Returns the dice."""
    bear = _creature("animals.brown_bear", hp=34)
    me = SubjectReference(kind="creature", subject_id=bear.subject_id)
    them = SubjectReference(kind="character", subject_id=target.subject_id)
    order = (
        InitiativeEntry(subject=me, total=20),
        InitiativeEntry(subject=them, total=10),
    )
    doc, _ = coordination.start_encounter(
        TurnCoordination(), order, encounter_id=uuid4()
    )
    doc, _ = coordination.apply_edge(doc, "begin", me, begun_this_turn=False)
    if spent:
        doc, _ = coordination.take_reaction(doc, them)
    proposals = [
        _bite(bear, target, entry=e, multiattack=True).model_dump(
            mode="json", exclude_none=True
        )
        | ({"visibility": "hidden"} if hidden else {})
        for e in ("Bite", "Claw")
    ]
    dice = dice or MagicMock()
    dice.roll.side_effect = lambda expression: DiceResult(
        expression=expression, raw_rolls=(2,), chosen=2
    )
    RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        subject_loader=lambda _story, _ref: bear,
        coordination_loader=lambda _story: StoredCoordination(_STORY_ID, 1, doc),
    ).adjudicate(
        _make_assembled(),
        _make_session(DiceHandling.AI_ROLLS),
        target,
        dice,
        provider=_FakeProvider(proposals),
        story_id=_STORY_ID,
        originating_turn_id=_TURN_ID,
    )
    return dice


def _untyped_berserker(level: int) -> TurnCharacter:
    """A Berserker *level* on the selected release with Retaliation's C23
    facts removed (its progression entry kept): a missing-fact mutation, so
    its damage is held by the damage route's own guard (C23 offers it to the
    player instead: test_retaliation)."""
    sub = "classes.barbarian.path_of_the_berserker"
    feature = (f"{sub}.retaliation", "retaliation")
    base = selected_index()
    found = base.component(*feature)
    assert found is not None
    kept = tuple(
        f.fact for f in found.facts if isinstance(f.fact, ProgressionEntryFact)
    )
    assert 0 < len(kept) < len(found.facts)
    index = _with_facts({feature: kept}, base)
    state = legal_character(index, "classes.barbarian", level, subclass=sub)
    return srd_character(state, index=index)


def test_a_reaction_spent_in_the_encounter_reaches_the_damage_guard() -> None:
    """Service -> adapter -> ``prepare`` -> ``preflight``: Retaliation refuses
    the bear's Multiattack before any die while the Berserker's Reaction is
    unspent, and the turn rolls once the encounter records it spent."""
    berserker = _untyped_berserker(10)
    dice = MagicMock()
    with pytest.raises(AdjudicationRefusal, match="retaliation"):
        _bear_turn(berserker, dice=dice)
    assert dice.roll.call_args_list == []
    assert _bear_turn(berserker, spent=True).roll.call_args_list != []


def test_a_hidden_hit_holds_an_eligible_retaliation_before_any_die() -> None:
    """Retaliation (classes.md:365) states no sight requirement, so a hidden
    roll does not rule it out: the bear's hidden Multiattack on a Berserker
    whose Reaction is unspent fails before any die, its detail withheld
    (#231 AC6) and Retaliation named only on the backend cause. Spent, the
    hidden Multiattack rolls."""
    berserker = _untyped_berserker(11)
    dice = MagicMock()
    with pytest.raises(AdjudicationRefusal) as refused:
        _bear_turn(berserker, hidden=True, dice=dice)
    assert dice.roll.call_args_list == []
    assert "retaliation" in str(refused.value.__cause__)
    assert "retaliation" not in str(refused.value).lower()
    assert _bear_turn(berserker, spent=True, hidden=True).roll.call_args_list != []


def test_retaliation_needs_its_source_within_5_feet() -> None:
    """A creature the selection states is not within 5 feet can't trigger
    Retaliation; unstated, it still refuses."""
    berserker = _sheet(
        "classes.barbarian", 10, sub="classes.barbarian.path_of_the_berserker"
    )
    damage.preflight(berserker, DamageType.PIERCING, within_5_feet=False)
    with pytest.raises(AdjudicationRefusal, match="retaliation"):
        damage.preflight(berserker, DamageType.PIERCING, within_5_feet=None)


@pytest.mark.parametrize("condition", ["incapacitated", "unconscious"])
def test_a_target_that_cannot_take_reactions_is_not_held(condition: str) -> None:
    """Incapacitated (typed: no Reactions), or Unconscious, which includes
    it: neither Retaliation nor Cutting Words can answer, so the damage plays;
    able to react, each still refuses."""
    for cls, level, sub, names in (
        ("classes.barbarian", 10, "classes.barbarian.path_of_the_berserker", "retal"),
        ("classes.bard", 3, "classes.bard.college_of_lore", "cutting_words"),
    ):
        able = _sheet(cls, level, sub=sub)
        with pytest.raises(AdjudicationRefusal, match=names):
            damage.preflight(able, DamageType.PIERCING)
        down = ConditionInstance(
            instance_id="c22-down",
            condition=ConditionKind(condition),
            visibility="visible",  # type: ignore[arg-type]
        )
        damage.preflight(
            _sheet(cls, level, sub=sub, conditions=(down,)), DamageType.PIERCING
        )


@pytest.mark.parametrize(("light", "taken"), [("dim", 1), ("bright", 3)])
def test_a_weapon_attack_reads_a_night_spirit_targets_light(
    light: str, taken: int
) -> None:
    """A character's Club (1d4 - 1: 3 on a 4) hits a Night Spirit character
    (a Wizard 19 holding it through its Epic Boon, the Boon's own +1 recorded
    on Charisma): in Dim Light its Resistance halves the damage; in Bright
    Light it takes all of it (the selection's ``target_light`` reaches the
    damage)."""
    from tests.pipeline.rpg.test_ac1_contributor_comparison import _character

    target = _character(
        {
            "cls": "classes.wizard",
            "level": 19,
            "feat": "feats.boon_of_the_night_spirit",
            "feat_source": ["classes.wizard.epic_boon", "epic_boon"],
            "increase": "charisma",
        }
    )
    # Melee, 5 ft: the attacker's Darkvision range decides what Dim Light hides.
    proposal = _proposal(target, target_light=light, distance_ft=5)
    record = _run(_attacker(CLUB), target, proposal, _dice((15,), (4,)))
    provenance = json.loads(record.modifiers_json)
    assert provenance["damage"]["taken"] == taken, provenance["damage"]


def _c23_orc(character: TurnCharacter) -> TurnCharacter:
    """*character* read with Relentless Endurance as superseded C23 recorded
    it (untyped): the historical refusals. Typed (C24) the acting Orc is
    asked instead (``test_relentless_endurance_c24``)."""
    return dataclasses.replace(
        character, index=as_c23(("character_origins.orc", "relentless_endurance"))
    )


def test_a_second_hit_on_an_orc_is_judged_on_the_turns_summed_bound() -> None:
    """Untyped (C23). Bite at most 19, Claw 11: at 40 Hit Points the two
    together can't drop the Fighter 10, so the Claw after the Bite rolls
    (#231 M1: formerly refused for following it); at 25 the Claw, judged on
    the 6 the Bite can leave, refuses before any die. A Human takes both."""
    champion = "classes.fighter.champion"

    def fighter(current: int, species: str = "orc") -> TurnCharacter:
        hp = HitPoints(current=current, maximum=40, temporary=0)
        made = _sheet(
            "classes.fighter", 10, sub=champion, species=species, hit_points=hp
        )
        return _c23_orc(made) if species == "orc" else made

    assert _bear_turn(fighter(40)).roll.call_args_list != []
    with pytest.raises(AdjudicationRefusal, match="relentless_endurance"):
        _bear_turn(fighter(25))
    assert _bear_turn(fighter(25, "human")).roll.call_args_list != []


def test_only_damage_to_an_orc_above_zero_counts_toward_the_turn_guard() -> None:
    """``relentless_targets`` names the Orc a bite reaches, not an Orc already
    at 0 Hit Points (no drop to answer), nor a Human. Untyped (C23)."""
    bear = _creature("animals.brown_bear", hp=34)
    subjects = {("creature", str(bear.subject_id)): bear}
    adapter = D20RulesSystemAdapter()
    for current, named in ((5, True), (0, False)):
        target = _c23_orc(_orc(current))
        found = adapter.relentless_targets(_bite(bear, target), target, subjects)
        assert found == ({("character", str(target.subject_id))} if named else set())
    human = _sheet("classes.wizard", 3, species="human")
    assert adapter.relentless_targets(_bite(bear, human), human, subjects) == set()


def test_only_ring_of_resistance_works_unattuned_per_the_pinned_source() -> None:
    """Every damage and fall item prints "(Requires Attunement" in its type
    line (magic-items.md) except those ``active_items`` lets work unattuned."""
    text = REPO / "docs/sources/community/dnd-5e-srd-markdown/magic-items.md"
    lines = text.read_text(encoding="utf-8").splitlines()
    for key in {*defense.DAMAGE_ITEMS, *falls.FALL_ITEMS}:
        name = key.split(".", 1)[1].replace("_", " ")
        [at] = [
            i
            for i, line in enumerate(lines)
            if line.startswith("#")
            and re.sub(r"[^a-z ]", "", line.lower()).strip() == name
        ]
        typeline = next(x for x in lines[at + 1 : at + 6] if x.strip())
        assert ("Requires Attunement" not in typeline) == (
            key in defense._UNATTUNED_ITEMS
        ), (key, typeline)


def _inflated(cls: str, level: int) -> TurnCharacter:
    """*cls* *level* whose sheet records its walk Speed 10 feet above what
    its source grants (a legacy sheet stored before AC2's check)."""
    bare = _sheet(cls, level, species="human")
    [walk] = [s for s in bare.stored.state.speeds or () if s.mode.value == "walk"]
    raised = walk.model_copy(update={"feet": walk.feet + 10})
    return _sheet(cls, level, species="human", speeds=(raised,))


@pytest.mark.parametrize(
    ("cls", "level"),
    [
        pytest.param("classes.barbarian", 5, id="increase-folded-in"),
        pytest.param("classes.wizard", 3, id="ordinary-inflated"),
    ],
)
def test_a_recorded_speed_its_sources_dont_grant_holds_every_move(
    cls: str, level: int
) -> None:
    """Whether or not a feature changes its Speed, a sheet recording a Speed
    its sources don't grant is held before any move is priced."""
    priced = spatial_turn.price_character(_inflated(cls, level))
    assert priced is not None
    assert priced[0].held == spatial_turn.SPEED_UNVALIDATED


def test_a_valid_sheet_moves_and_an_omitted_walk_cannot_be_priced() -> None:
    valid = _sheet("classes.wizard", 3, species="human")
    priced = spatial_turn.price_character(valid)
    assert priced is not None and priced[0].held is None
    assert spatial_turn.speed_hold(valid) is None
    bare = _sheet("classes.wizard", 3, species="human", speeds=())
    assert spatial_turn.price_character(bare) is None  # no walking Speed recorded


def _strength(character: TurnCharacter, score: int) -> TurnCharacter:
    """*character* with base Strength set so its adjusted score is *score*."""
    state = character.stored.state
    assert character.index is not None and state.ability_scores is not None
    adjusted, _ = ability_score(character.index, state, AbilityScore.STRENGTH)
    base = state.ability_scores.strength + score - adjusted
    scores = state.ability_scores.model_copy(update={"strength": base})
    return srd_character(
        state.model_copy(update={"ability_scores": scores}),
        items=character.items,
        index=character.index,
    )


@pytest.mark.parametrize(
    ("armor", "score", "held"),
    [
        ("equipment.armor.chain_mail", 12, True),  # Strength 13 required
        ("equipment.armor.chain_mail", 13, False),
        ("equipment.armor.plate_armor", 14, True),  # Strength 15 required
        ("equipment.armor.plate_armor", 15, False),
        ("equipment.armor.ring_mail", 8, False),  # heavy, no requirement
    ],
)
def test_worn_armor_below_its_strength_requirement_holds_the_move(
    armor: str, score: int, held: bool
) -> None:
    """equipment.md: armor with a Strength value reduces the wearer's Speed
    unless their Strength meets it; that rule is prose-bound (untyped), so
    the move is held below the requirement and plays at or above it."""
    fighter = _strength(
        _sheet("classes.fighter", 3, species="human", items=(armor,)), score
    )
    priced = spatial_turn.price_character(fighter)
    assert priced is not None
    assert priced[0].held == (spatial_turn.ARMOR_STRENGTH_HELD if held else None)
